"""How good is the alert system?

The season is simulated, so the days on which each athlete was deliberately
disrupted (poor sleep, extra fatigue and soreness) are known. That answer key is
never available to the scoring pipeline; it is used here to measure it.

Protocol
--------
* Thresholds and model weights are fitted on *tuning* seasons only.
* Every number reported comes from separate *evaluation* seasons.
* Methods are compared at the same alert budget, so a method cannot look better
  simply by flagging more athletes.

What this can and cannot show: it shows which scoring design recovers this kind
of disruption best. It says nothing about injury, and real athletes will not
behave exactly like the simulator.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

from src.config import load_config
from src.feature_engineering import FeatureOptions, build_feature_frame, summarize_testing
from src.generate_demo_data import simulate
from src.metrics import FACTOR_INPUTS, combine_concerns, concern_values
from src.paths import REPORTS_DIR

TUNING_SEEDS = tuple(range(1000, 1020))
EVALUATION_SEEDS = tuple(range(2000, 2040))
ALERT_BUDGET = 0.10
FACTORS = list(FACTOR_INPUTS)

LEGACY = FeatureOptions(lag_load=False, test_day_baseline=False, count_complete_observations=False)
LAG_ONLY = FeatureOptions(lag_load=True, test_day_baseline=False, count_complete_observations=True)
FIXED = FeatureOptions()

RAW_COLUMNS = {
    "sleep": ("sleep_hours", -1.0),
    "fatigue": ("fatigue_1_10", 1.0),
    "soreness": ("soreness_1_10", 1.0),
    "cmj": ("jump_height_cm", -1.0),
    "rsi": ("rsi_mod", -1.0),
    "load": ("load_prior_day_au", 1.0),
}

# The method the pipeline actually runs: both timing fixes, original weighting.
SHIPPED = "test_day_baseline"

METHOD_LABELS = {
    "original": "Original pipeline",
    "lagged_load": "Fix 1: yesterday's load, not today's",
    "test_day_baseline": "Fix 1+2: jump baseline from test days (shipped)",
    "combined_z": "Tried: combine z-scores instead of averaging",
    "no_load": "Sensitivity: drop the load factor",
    "fresh_tests": "Sensitivity: jump tests count on test day only",
    "wellness_only": "Sensitivity: self-report factors only",
    "max_z": "Alternative: largest single deviation",
    "team_cutoffs": "Alternative: team-wide cutoffs, no personal baseline",
    "isolation_forest": "Alternative: isolation forest (unsupervised)",
    "logistic": "Upper reference: logistic regression (needs labels)",
}


@dataclass
class Season:
    seed: int
    frames: dict[bool | str, pd.DataFrame]
    labels: np.ndarray
    eligible: np.ndarray


def build_season(seed: int, config: dict, heterogeneity: float) -> Season:
    """Simulate one season and compute features under each timing option."""
    raw = simulate(config["data"], seed=seed, heterogeneity=heterogeneity)
    testing_session, _ = summarize_testing(raw["testing_long"], raw["athletes"])
    frames = {
        name: build_feature_frame(
            raw["sessions"], raw["wellness"], testing_session, raw["athletes"], config["analytics"], options
        )
        for name, options in [("original", LEGACY), ("lagged_load", LAG_ONLY), ("fixed", FIXED)]
    }
    keys = frames["fixed"][["athlete_id", "date"]]
    for frame in frames.values():
        assert frame[["athlete_id", "date"]].equals(keys), "feature frames are not row-aligned"
    truth = set(zip(raw["ground_truth_events"]["athlete_id"], raw["ground_truth_events"]["date"], strict=True))
    labels = np.array([(a, d) in truth for a, d in zip(keys["athlete_id"], keys["date"], strict=True)])
    eligible = (
        frames["fixed"]["baseline_observations"] >= int(config["analytics"]["minimum_baseline_observations"])
    ).to_numpy()
    return Season(seed, frames, labels, eligible)


def rule_penalty(frame: pd.DataFrame, weights: dict, method: str, z_cap: float | None, drop=()) -> np.ndarray:
    """Vector of rule-based penalties for every row of a feature frame."""
    output = np.zeros(len(frame))
    for index, row in enumerate(frame.to_dict("records")):
        concerns = {k: v for k, v in concern_values(row, z_cap).items() if k not in drop}
        output[index] = combine_concerns(concerns, weights, method)
    return output


def stale_tests_removed(frame: pd.DataFrame) -> pd.DataFrame:
    """Blank jump-test signals carried forward from an earlier day."""
    result = frame.copy()
    result.loc[result["days_since_cmj"] != 0, ["cmj_z", "rsi_z"]] = np.nan
    return result


def concern_matrix(frame: pd.DataFrame, z_cap: float) -> np.ndarray:
    """Six one-sided deviations plus a flag per factor for "not measured"."""
    matrix = np.zeros((len(frame), 2 * len(FACTORS)))
    for index, row in enumerate(frame.to_dict("records")):
        concerns = concern_values(row, z_cap)
        for column, factor in enumerate(FACTORS):
            if factor in concerns:
                matrix[index, column] = concerns[factor]
            else:
                matrix[index, len(FACTORS) + column] = 1.0
    return matrix


def max_concern(frame: pd.DataFrame, z_cap: float) -> np.ndarray:
    return np.array([max(concern_values(r, z_cap).values(), default=0.0) for r in frame.to_dict("records")])


def team_reference(seasons: list[Season]) -> dict[str, tuple[float, float]]:
    """One roster-wide mean and SD per raw measure, fitted on tuning seasons."""
    stacked = pd.concat([s.frames["fixed"].loc[s.eligible] for s in seasons])
    return {f: (float(stacked[c].mean()), float(stacked[c].std())) for f, (c, _) in RAW_COLUMNS.items()}


def team_cutoff_penalty(frame: pd.DataFrame, reference: dict, weights: dict, z_cap: float) -> np.ndarray:
    z = pd.DataFrame(index=frame.index)
    for factor, (column, _) in RAW_COLUMNS.items():
        mean, sd = reference[factor]
        z[FACTOR_INPUTS[factor][0]] = (frame[column] - mean) / sd
    return rule_penalty(z, weights, "combined_z", z_cap)


class Scorers:
    """Every competing method, fitted once on the tuning seasons."""

    def __init__(self, tuning: list[Season], config: dict):
        analytics = config["analytics"]
        self.weights = analytics["readiness_weights"]
        self.z_cap = float(analytics["robust_z_cap"])
        self.reference = team_reference(tuning)
        x = np.vstack([concern_matrix(s.frames["fixed"].loc[s.eligible], self.z_cap) for s in tuning])
        y = np.concatenate([s.labels[s.eligible] for s in tuning])
        self.logistic = LogisticRegression(max_iter=2000).fit(x, y)
        self.forest = IsolationForest(n_estimators=200, max_samples=512, random_state=0).fit(x)

    def score(self, season: Season) -> dict[str, np.ndarray]:
        keep = season.eligible
        original = season.frames["original"].loc[keep]
        lagged = season.frames["lagged_load"].loc[keep]
        fixed = season.frames["fixed"].loc[keep]
        matrix = concern_matrix(fixed, self.z_cap)
        return {
            # The original code had no cap on z.
            "original": rule_penalty(original, self.weights, "weighted_mean", None),
            "lagged_load": rule_penalty(lagged, self.weights, "weighted_mean", self.z_cap),
            "test_day_baseline": rule_penalty(fixed, self.weights, "weighted_mean", self.z_cap),
            "combined_z": rule_penalty(fixed, self.weights, "combined_z", self.z_cap),
            "no_load": rule_penalty(fixed, self.weights, "weighted_mean", self.z_cap, drop=("load",)),
            "fresh_tests": rule_penalty(stale_tests_removed(fixed), self.weights, "weighted_mean", self.z_cap),
            "wellness_only": rule_penalty(
                fixed, self.weights, "weighted_mean", self.z_cap, drop=("cmj", "rsi", "load")
            ),
            "max_z": max_concern(fixed, self.z_cap),
            "team_cutoffs": team_cutoff_penalty(fixed, self.reference, self.weights, self.z_cap),
            "isolation_forest": -self.forest.score_samples(matrix),
            "logistic": self.logistic.predict_proba(matrix)[:, 1],
        }


def bootstrap_interval(values: np.ndarray, seed: int = 0, draws: int = 4000) -> tuple[float, float]:
    """95% percentile interval for the mean, resampling whole seasons."""
    rng = np.random.default_rng(seed)
    samples = rng.choice(values, size=(draws, len(values)), replace=True).mean(axis=1)
    return float(np.percentile(samples, 2.5)), float(np.percentile(samples, 97.5))


def operating_point(scores: np.ndarray, labels: np.ndarray, threshold: float) -> dict[str, float]:
    flagged = scores > threshold
    hits = int((flagged & labels).sum())
    return {
        "alert_rate": float(flagged.mean()),
        "recall": hits / max(int(labels.sum()), 1),
        "precision": hits / max(int(flagged.sum()), 1),
        "false_alerts_per_athlete_week": float((flagged & ~labels).sum() / len(labels) * 7.0),
    }


def evaluate(
    config: dict | None = None,
    heterogeneity: float | None = None,
    tuning_seeds: tuple[int, ...] = TUNING_SEEDS,
    evaluation_seeds: tuple[int, ...] = EVALUATION_SEEDS,
    budget: float = ALERT_BUDGET,
) -> dict[str, pd.DataFrame | dict]:
    config = config or load_config()
    if heterogeneity is None:
        heterogeneity = float(config["data"]["athlete_heterogeneity"])

    tuning = [build_season(seed, config, heterogeneity) for seed in tuning_seeds]
    scorers = Scorers(tuning, config)
    tuning_scores = [scorers.score(s) for s in tuning]
    pooled = {m: np.concatenate([t[m] for t in tuning_scores]) for m in METHOD_LABELS}
    budgets = [0.02, 0.05, budget, 0.15, 0.20, 0.30]
    thresholds = {m: {b: float(np.quantile(v, 1.0 - b)) for b in budgets} for m, v in pooled.items()}

    per_season: list[dict] = []
    curve: list[dict] = []
    evaluation_scores: list[tuple[np.ndarray, np.ndarray]] = []
    original_scores: list[tuple[np.ndarray, np.ndarray]] = []
    for seed in evaluation_seeds:
        season = build_season(seed, config, heterogeneity)
        labels = season.labels[season.eligible]
        season_scores = scorers.score(season)
        evaluation_scores.append((labels, season_scores[SHIPPED]))
        original_scores.append((labels, season_scores["original"]))
        for method, scores in season_scores.items():
            per_season.append(
                {
                    "seed": seed,
                    "method": method,
                    "average_precision": float(average_precision_score(labels, scores)),
                    "roc_auc": float(roc_auc_score(labels, scores)),
                    "base_rate": float(labels.mean()),
                    **operating_point(scores, labels, thresholds[method][budget]),
                }
            )
            for level in budgets:
                curve.append(
                    {"seed": seed, "method": method, "budget": level,
                     **operating_point(scores, labels, thresholds[method][level])}
                )

    per_season_frame = pd.DataFrame(per_season)
    metrics = ["average_precision", "roc_auc", "recall", "precision", "alert_rate", "false_alerts_per_athlete_week"]
    summary_rows = []
    for method, label in METHOD_LABELS.items():
        block = per_season_frame[per_season_frame["method"] == method]
        row: dict = {"method": method, "label": label}
        for metric in metrics:
            row[metric] = float(block[metric].mean())
        for metric in ["average_precision", "recall", "precision"]:
            row[f"{metric}_ci_low"], row[f"{metric}_ci_high"] = bootstrap_interval(block[metric].to_numpy())
        summary_rows.append(row)
    curve_frame = (
        pd.DataFrame(curve).groupby(["method", "budget"], as_index=False)[
            ["alert_rate", "recall", "precision", "false_alerts_per_athlete_week"]
        ].mean()
    )
    curve_frame["label"] = curve_frame["method"].map(METHOD_LABELS)

    # Thresholds that would spend exactly the budget, fitted on tuning seasons:
    # score 80 at the Monitor boundary, Discuss for the top quarter of alerts.
    shipped = pooled[SHIPPED]
    calibration = {
        "monitor_penalty": float(np.quantile(shipped, 1.0 - budget)),
        "discuss_penalty": float(np.quantile(shipped, 1.0 - budget / 4.0)),
    }
    calibration["points_per_unit"] = 20.0 / calibration["monitor_penalty"]
    calibration["monitor_threshold"] = 100.0 - calibration["points_per_unit"] * calibration["discuss_penalty"]

    # The operating point of the thresholds that are actually configured.
    profile = config["analytics"]["scoring_profiles"]["weighted_mean"]
    configured = (100.0 - float(profile["normal"])) / float(profile["points_per_unit"])
    configured_points = []
    for labels, scores in evaluation_scores:
        configured_points.append(operating_point(scores, labels, configured))
    original_profile = {"points_per_unit": 18.0, "normal": 80.0}
    original_cut = (100.0 - original_profile["normal"]) / original_profile["points_per_unit"]
    original_points = [operating_point(scores, labels, original_cut) for labels, scores in original_scores]
    calibration["original_pipeline_on_evaluation"] = {
        key: round(float(np.mean([point[key] for point in original_points])), 4) for key in original_points[0]
    }
    calibration["configured_thresholds_on_evaluation"] = {
        key: round(float(np.mean([point[key] for point in configured_points])), 4)
        for key in configured_points[0]
    }

    meta = {
        "heterogeneity": heterogeneity,
        "alert_budget": budget,
        "tuning_seasons": len(tuning_seeds),
        "evaluation_seasons": len(evaluation_seeds),
        "base_rate": float(per_season_frame["base_rate"].mean()),
        "calibration": calibration,
        "logistic_weights": dict(zip(FACTORS, scorers.logistic.coef_[0][: len(FACTORS)].round(3).tolist(), strict=True)),
    }
    return {"summary": pd.DataFrame(summary_rows), "curve": curve_frame, "per_season": per_season_frame, "meta": meta}


def run(output_dir: Path = REPORTS_DIR / "alert_quality", quick: bool = False) -> dict:
    """Evaluate the configured scenario and the identical-athlete scenario."""
    output_dir.mkdir(parents=True, exist_ok=True)
    seeds = (
        {"tuning_seeds": TUNING_SEEDS[:3], "evaluation_seeds": EVALUATION_SEEDS[:4]} if quick else {}
    )
    config = load_config()
    main_result = evaluate(config, **seeds)
    same_athletes = evaluate(config, heterogeneity=0.0, **seeds)

    main_result["summary"].round(4).to_csv(output_dir / "method_comparison.csv", index=False)
    main_result["curve"].round(4).to_csv(output_dir / "alert_budget_curve.csv", index=False)
    scenario = pd.concat(
        [
            main_result["summary"].assign(scenario="Athletes differ"),
            same_athletes["summary"].assign(scenario="Athletes identical"),
        ]
    )
    scenario[["scenario", "method", "label", "average_precision", "recall", "precision"]].round(4).to_csv(
        output_dir / "scenario_comparison.csv", index=False
    )
    (output_dir / "evaluation_meta.json").write_text(json.dumps(main_result["meta"], indent=2), encoding="utf-8")
    return main_result


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure alert quality against the simulator's answer key.")
    parser.add_argument("--quick", action="store_true", help="Few seasons; for smoke tests and CI.")
    parser.add_argument("--output-dir", type=Path, default=REPORTS_DIR / "alert_quality")
    args = parser.parse_args()
    result = run(args.output_dir, args.quick)
    columns = ["label", "average_precision", "roc_auc", "recall", "precision", "alert_rate"]
    print(result["summary"][columns].round(3).to_string(index=False))
    print(json.dumps(result["meta"], indent=2))


if __name__ == "__main__":
    main()
