"""Statistical analyses with a known right answer.

Each analysis answers a staff question *and*, because the season is simulated,
can be checked against the effect the simulator actually planted. That turns
"the model found an effect" into "the method recovers an effect of this size
with this much data", including the cases where it cannot.
"""

from __future__ import annotations

import argparse
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.tools.sm_exceptions import ConvergenceWarning

from src.config import load_config
from src.feature_engineering import load_clean, summarize_testing
from src.generate_demo_data import simulate
from src.paths import CLEAN_DIR, PROCESSED_DIR, REPORTS_DIR

# Effects written into src/generate_demo_data.py (per unit of the predictor).
PLANTED = {
    "away_game_sleep_hours": -0.35,
    "sleep_hours_per_100au": -100.0 / 1800.0,
    "fatigue_points_per_100au": 100.0 / 420.0,
    "soreness_points_per_100au": 100.0 / 700.0,
    "efg_per_sleep_hour": 0.18 / 30.0,
    "efg_per_fatigue_point": -0.13 / 30.0,
}


# --- Reliability ---------------------------------------------------------------
def intraclass_correlation(matrix: np.ndarray) -> dict[str, float]:
    """ICC(2,1) absolute agreement and ICC(3,1) consistency from a subjects x trials table."""
    x = np.asarray(matrix, dtype=float)
    x = x[np.isfinite(x).all(axis=1)]
    n, k = x.shape
    if n < 2 or k < 2:
        return {"icc_2_1": float("nan"), "icc_3_1": float("nan")}
    grand = x.mean()
    ms_rows = k * ((x.mean(axis=1) - grand) ** 2).sum() / (n - 1)
    ms_cols = n * ((x.mean(axis=0) - grand) ** 2).sum() / (k - 1)
    residual = x - x.mean(axis=1, keepdims=True) - x.mean(axis=0, keepdims=True) + grand
    ms_error = (residual**2).sum() / ((n - 1) * (k - 1))
    icc21 = (ms_rows - ms_error) / (ms_rows + (k - 1) * ms_error + k * (ms_cols - ms_error) / n)
    icc31 = (ms_rows - ms_error) / (ms_rows + (k - 1) * ms_error)
    return {"icc_2_1": float(icc21), "icc_3_1": float(icc31)}


def reliability_table(trials: pd.DataFrame) -> pd.DataFrame:
    """Trial-to-trial reliability for every test metric."""
    rows = []
    for (test, metric), block in trials.groupby(["test_name", "metric_name"]):
        wide = block.pivot_table(index="test_session_id", columns="trial_number", values="value")
        wide = wide.dropna()
        matrix = wide.to_numpy()
        within_variance = float(np.mean(matrix.var(axis=1, ddof=1)))
        typical_error = float(np.sqrt(within_variance))
        cv = float(np.median(matrix.std(axis=1, ddof=1) / np.abs(matrix.mean(axis=1)) * 100))
        between_sd = float(matrix.mean(axis=1).std(ddof=1))
        icc = intraclass_correlation(matrix)
        sem = between_sd * float(np.sqrt(max(0.0, 1.0 - icc["icc_2_1"])))
        rows.append(
            {
                "test_name": test,
                "metric_name": metric,
                "sessions": len(wide),
                "trials": wide.shape[1],
                **icc,
                "typical_error": typical_error,
                "median_cv_pct": cv,
                "sem": sem,
                "mdc95": 1.96 * float(np.sqrt(2.0)) * sem,
            }
        )
    return pd.DataFrame(rows)


# --- Planted-effect recovery -----------------------------------------------------
def monitoring_panel(raw: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Athlete-day panel with exposure from previous days and the schedule context."""
    panel = raw["sessions"][["date", "athlete_id", "external_load_au"]].merge(
        raw["wellness"], on=["date", "athlete_id"], how="left"
    )
    away_dates = set(raw["schedule"].loc[raw["schedule"]["location"] == "Away", "date"])
    panel["away_game"] = panel["date"].isin(away_dates).astype(int)
    panel = panel.sort_values(["athlete_id", "date"])
    previous = panel.groupby("athlete_id")["external_load_au"].shift(1)
    for days in (3, 7):
        panel[f"load_{days}d_100au"] = (
            previous.groupby(panel["athlete_id"]).rolling(days, min_periods=1).mean().reset_index(level=0, drop=True) / 100.0
        )
    return panel


def _fit_random_intercept(formula: str, data: pd.DataFrame):
    with warnings.catch_warnings():
        # statsmodels warns when the between-athlete variance sits at zero; the
        # fixed-effect estimates are still valid.
        warnings.simplefilter("ignore", ConvergenceWarning)
        warnings.simplefilter("ignore", UserWarning)
        return smf.mixedlm(formula, data, groups=data["athlete_id"]).fit(reml=True, method="lbfgs")


def _estimate(question: str, model, term: str, truth: float, unit: str, n: int) -> dict:
    low, high = model.conf_int().loc[term]
    return {
        "question": question,
        "term": term,
        "unit": unit,
        "observations": n,
        "planted_effect": truth,
        "estimate": float(model.params[term]),
        "ci_low": float(low),
        "ci_high": float(high),
        "p_value": float(model.pvalues[term]),
        "ci_covers_truth": bool(low <= truth <= high),
        "detected": bool(low > 0 or high < 0),
    }


def effect_recovery(raw: dict[str, pd.DataFrame]) -> pd.DataFrame:
    panel = monitoring_panel(raw)
    rows = []

    data = panel.dropna(subset=["sleep_hours", "load_3d_100au"])
    model = _fit_random_intercept("sleep_hours ~ away_game + load_3d_100au", data)
    rows.append(_estimate("Do away game days cost sleep?", model, "away_game",
                          PLANTED["away_game_sleep_hours"], "hours", len(data)))
    rows.append(_estimate("Does recent load cost sleep?", model, "load_3d_100au",
                          PLANTED["sleep_hours_per_100au"], "hours per 100 AU", len(data)))

    data = panel.dropna(subset=["fatigue_1_10", "load_3d_100au"])
    model = _fit_random_intercept("fatigue_1_10 ~ load_3d_100au", data)
    rows.append(_estimate("Does recent load raise fatigue?", model, "load_3d_100au",
                          PLANTED["fatigue_points_per_100au"], "points per 100 AU", len(data)))

    data = panel.dropna(subset=["soreness_1_10", "load_7d_100au"])
    model = _fit_random_intercept("soreness_1_10 ~ load_7d_100au", data)
    rows.append(_estimate("Does a heavy week raise soreness?", model, "load_7d_100au",
                          PLANTED["soreness_points_per_100au"], "points per 100 AU", len(data)))

    games = raw["game_performance"].merge(raw["wellness"], on=["date", "athlete_id"])
    games = games[(games["minutes"] >= 10)].dropna(subset=["efg_pct", "sleep_hours", "fatigue_1_10", "soreness_1_10"])
    model = _fit_random_intercept("efg_pct ~ sleep_hours + fatigue_1_10 + soreness_1_10", games)
    rows.append(_estimate("Does sleep move shooting efficiency?", model, "sleep_hours",
                          PLANTED["efg_per_sleep_hour"], "eFG per hour", len(games)))
    rows.append(_estimate("Does fatigue move shooting efficiency?", model, "fatigue_1_10",
                          PLANTED["efg_per_fatigue_point"], "eFG per point", len(games)))
    return pd.DataFrame(rows)


def repeated_season_check(seeds: range = range(3000, 3040)) -> pd.DataFrame:
    """Is one season's miss bad luck or a biased method? Re-run many seasons.

    A sound 95% interval should cover the planted effect in about 95% of them,
    and the average estimate should sit on the planted value.
    """
    settings = load_config()["data"]
    seasons = pd.concat([effect_recovery(simulate(settings, seed=seed)) for seed in seeds], ignore_index=True)
    summary = seasons.groupby(["question", "term", "unit", "planted_effect"], sort=False).agg(
        seasons=("estimate", "size"),
        mean_estimate=("estimate", "mean"),
        sd_estimate=("estimate", "std"),
        ci_coverage=("ci_covers_truth", "mean"),
        detection_rate=("detected", "mean"),
    )
    return summary.reset_index()


# --- Power ----------------------------------------------------------------------
def required_sample_size(correlation: float, power: float = 0.80, alpha: float = 0.05) -> int:
    """Observations needed to detect a correlation (Fisher z approximation)."""
    if not 0 < abs(correlation) < 1:
        raise ValueError("correlation must be between -1 and 1, and not zero")
    z_alpha = stats.norm.ppf(1 - alpha / 2)
    z_power = stats.norm.ppf(power)
    return int(np.ceil(((z_alpha + z_power) / np.arctanh(abs(correlation))) ** 2 + 3))


def performance_power(raw: dict[str, pd.DataFrame]) -> dict:
    """Could one season ever show that recovery affects shooting efficiency?"""
    games = raw["game_performance"].merge(raw["wellness"], on=["date", "athlete_id"])
    games = games[games["minutes"] >= 10].dropna(subset=["efg_pct", "sleep_hours", "fatigue_1_10", "soreness_1_10"])
    signal = (
        0.18 * (games["sleep_hours"] - 7.5) - 0.13 * (games["fatigue_1_10"] - 3.0) - 0.09 * (games["soreness_1_10"] - 3.0)
    )
    # Correlation implied by the planted slope (signal / 30) and observed spread.
    implied = float(signal.std(ddof=1) / 30.0 / games["efg_pct"].std(ddof=1))
    needed = required_sample_size(implied)
    return {
        "player_games_available": int(len(games)),
        "true_correlation_implied": round(implied, 4),
        "player_games_needed_for_80pct_power": needed,
        "seasons_needed": round(needed / max(len(games), 1), 1),
    }


# --- Within versus between, and multiple comparisons ------------------------------
def within_between_decomposition(game_readiness: pd.DataFrame) -> pd.DataFrame:
    """Separate "a better day for this athlete" from "athletes who tend to score higher"."""
    data = game_readiness[game_readiness["minutes"] >= 10].dropna(
        subset=["readiness_score", "performance_index_per36"]
    ).copy()
    data["athlete_mean"] = data.groupby("athlete_id")["readiness_score"].transform("mean")
    data["within_athlete"] = (data["readiness_score"] - data["athlete_mean"]) / 10.0
    data["between_athletes"] = data["athlete_mean"] / 10.0
    model = _fit_random_intercept("performance_index_per36 ~ within_athlete + between_athletes", data)
    rows = []
    for term in ["within_athlete", "between_athletes"]:
        low, high = model.conf_int().loc[term]
        rows.append(
            {"comparison": term, "index_points_per_10_score": float(model.params[term]),
             "ci_low": float(low), "ci_high": float(high), "p_value": float(model.pvalues[term]),
             "observations": len(data)}
        )
    return pd.DataFrame(rows)


def per_athlete_associations(game_readiness: pd.DataFrame, min_games: int = 15) -> pd.DataFrame:
    """One test per athlete invites false discoveries; show the correction."""
    rows = []
    data = game_readiness[game_readiness["minutes"] >= 10].dropna(
        subset=["readiness_score", "performance_index_per36"]
    )
    for athlete, block in data.groupby("athlete_id"):
        if len(block) < min_games:
            continue
        result = stats.spearmanr(block["readiness_score"], block["performance_index_per36"])
        rows.append({"athlete_id": athlete, "games": len(block), "spearman_rho": float(result.statistic),
                     "p_value": float(result.pvalue)})
    table = pd.DataFrame(rows)
    if not table.empty:
        table["p_value_bh"] = multipletests(table["p_value"], method="fdr_bh")[1]
    return table


# --- Audit of the old test-change rule ---------------------------------------------
def change_rule_audit(testing_session: pd.DataFrame, new_changes: pd.DataFrame) -> pd.DataFrame:
    """Share of sessions each rule calls a meaningful change, by test."""
    rows = []
    for (_, test, _, _), group in testing_session.groupby(["athlete_id", "test_name", "metric_name", "side"]):
        group = group.sort_values("date")
        dates = group["date"].to_numpy()
        means = group["session_mean"].to_numpy()
        sds = group["session_sd"].to_numpy()
        for index in range(len(group)):
            prior = (dates < dates[index]) & (dates >= dates[index] - np.timedelta64(28, "D"))
            if prior.sum() < 3:
                rows.append({"test_name": test, "evaluable": False, "flagged": False})
                continue
            threshold = max(np.median(sds[prior]), 0.2 * means[prior].std(ddof=1))
            rows.append({"test_name": test, "evaluable": True, "flagged": abs(means[index] - means[prior].mean()) > threshold})
    old = pd.DataFrame(rows).groupby("test_name").agg(
        sessions=("evaluable", "size"), evaluable=("evaluable", "sum"), flagged=("flagged", "sum")
    )
    old["rule"] = "Original: 28 days, max(typical error, 0.2 SD)"
    new = new_changes.assign(
        evaluable=new_changes["change_signal"] != "Building baseline", flagged=new_changes["exceeds_threshold"] == 1
    ).groupby("test_name").agg(sessions=("evaluable", "size"), evaluable=("evaluable", "sum"), flagged=("flagged", "sum"))
    new["rule"] = "Current: last 8 sessions, 90% prediction interval"
    table = pd.concat([old, new]).reset_index()
    table["flag_rate_pct"] = (table["flagged"] / table["evaluable"].where(table["evaluable"] > 0) * 100).round(1)
    return table[["rule", "test_name", "sessions", "evaluable", "flagged", "flag_rate_pct"]]


def run(
    clean_dir: Path = CLEAN_DIR,
    processed_dir: Path = PROCESSED_DIR,
    output_dir: Path = REPORTS_DIR / "statistics",
    repeated_seeds: range = range(3000, 3040),
) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    season = load_clean(clean_dir)
    testing_session, _ = summarize_testing(season["testing_long"], season["athletes"])
    changes = pd.read_csv(processed_dir / "testing_change_analysis.csv", parse_dates=["date"])
    game_readiness = pd.read_csv(processed_dir / "game_readiness.csv", parse_dates=["date"])

    tables = {
        "reliability": reliability_table(season["testing_long"]),
        "effect_recovery": effect_recovery(season),
        "within_between": within_between_decomposition(game_readiness),
        "per_athlete_associations": per_athlete_associations(game_readiness),
        "change_rule_audit": change_rule_audit(testing_session, changes),
        "repeated_seasons": repeated_season_check(repeated_seeds),
    }
    for name, table in tables.items():
        table.round(5).to_csv(output_dir / f"{name}.csv", index=False)
    power = performance_power(season)
    (output_dir / "performance_power.json").write_text(json.dumps(power, indent=2), encoding="utf-8")
    return {**tables, "power": power}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the statistical analyses.")
    parser.add_argument("--output-dir", type=Path, default=REPORTS_DIR / "statistics")
    args = parser.parse_args()
    results = run(output_dir=args.output_dir)
    for name, value in results.items():
        print(f"\n== {name} ==")
        print(value.round(4).to_string(index=False) if isinstance(value, pd.DataFrame) else json.dumps(value, indent=2))


if __name__ == "__main__":
    main()
