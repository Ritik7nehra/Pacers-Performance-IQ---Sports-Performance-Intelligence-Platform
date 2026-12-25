"""Turn the cleaned source tables into analytical marts.

Timing rule used everywhere in this module: a row dated *D* describes what staff
know on the **morning of D**. Wellness and jump tests are collected that
morning; training and game load from day D has not happened yet, so load
features stop at D-1.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import load_config
from src.metrics import change_threshold, readiness_result, rolling_robust_z
from src.paths import CLEAN_DIR, CONFIG_DIR, PROCESSED_DIR
from src.quality.contracts import validate_sources

CMJ_METRICS = ["jump_height_cm", "rsi_mod", "peak_power_w_per_kg"]
STATUS_ORDER = ["Normal", "Monitor", "Discuss", "Building baseline"]


@dataclass(frozen=True)
class FeatureOptions:
    """Switches for the three data-timing decisions.

    The defaults are the correct ones. Turning them off reproduces the earlier
    behaviour so the alert evaluation can measure what each fix is worth.
    """

    lag_load: bool = True
    test_day_baseline: bool = True
    count_complete_observations: bool = True


def _read_csv(path: Path, date_columns: Iterable[str] = ("date",)) -> pd.DataFrame:
    frame = pd.read_csv(path)
    for column in date_columns:
        if column in frame.columns:
            frame[column] = pd.to_datetime(frame[column], errors="coerce")
    return frame


def _write_csv(frame: pd.DataFrame, path: Path) -> None:
    serializable = frame.copy()
    for column in serializable.columns:
        if pd.api.types.is_datetime64_any_dtype(serializable[column]):
            serializable[column] = serializable[column].dt.strftime("%Y-%m-%d")
    serializable.to_csv(path, index=False)


def summarize_testing(testing: pd.DataFrame, athletes: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Collapse repeated trials into one row per test session and metric."""
    group_cols = ["test_session_id", "date", "athlete_id", "test_name", "metric_name", "side", "unit", "device"]
    session = (
        testing.groupby(group_cols, dropna=False)["value"]
        .agg(session_mean="mean", session_sd="std", trial_count="count", session_min="min", session_max="max")
        .reset_index()
    )
    usable = (session["trial_count"] >= 2) & (session["session_mean"].abs() > 1e-12)
    session["session_cv_pct"] = (session["session_sd"] / session["session_mean"].abs() * 100.0).where(usable)
    session = session.merge(
        athletes[["athlete_id", "position_group", "role_tier"]],
        on="athlete_id",
        how="left",
    )

    reliability = (
        session.groupby(["test_name", "metric_name", "unit", "position_group"], dropna=False)
        .agg(
            n_sessions=("test_session_id", "nunique"),
            median_session_cv_pct=("session_cv_pct", "median"),
            p90_session_cv_pct=("session_cv_pct", lambda x: x.quantile(0.90)),
            median_trial_count=("trial_count", "median"),
        )
        .reset_index()
    )
    reliability["variability_band"] = pd.cut(
        reliability["median_session_cv_pct"],
        bins=[-np.inf, 5.0, 10.0, np.inf],
        labels=["Low within-session variability", "Moderate variability", "Review protocol/metric"],
    ).astype(str)
    return session, reliability


def build_test_change_analysis(
    session: pd.DataFrame,
    max_sessions: int = 8,
    min_sessions: int = 3,
    max_age_days: int = 200,
    prediction_level: float = 0.90,
) -> pd.DataFrame:
    """Flag test sessions that sit outside the athlete's own prediction interval.

    The baseline is the last ``max_sessions`` sessions rather than a fixed number
    of days, so monthly tests (sprint, strength, change of direction) can build
    one too.
    """
    rows: list[dict[str, object]] = []
    group_columns = ["athlete_id", "test_name", "metric_name", "side"]

    for _, group in session.groupby(group_columns, dropna=False):
        group = group.sort_values("date").reset_index(drop=True)
        dates = group["date"].to_numpy()
        means = group["session_mean"].to_numpy(dtype=float)
        sds = group["session_sd"].to_numpy(dtype=float)
        counts = group["trial_count"].to_numpy(dtype=float)
        for index, current in enumerate(group.to_dict("records")):
            oldest = dates[index] - np.timedelta64(max_age_days, "D")
            prior = [i for i in range(index) if oldest <= dates[i] < dates[index]][-max_sessions:]
            enough = len(prior) >= min_sessions
            typical_error = float(np.nanmedian(sds[prior])) if enough else float("nan")
            mean_error = typical_error / float(np.sqrt(np.median(counts[prior]))) if enough else float("nan")
            limits = change_threshold(means[prior] if enough else [], mean_error, prediction_level)

            delta = current["session_mean"] - limits.baseline_mean
            raw_change_pct = (
                delta / abs(limits.baseline_mean) * 100.0
                if np.isfinite(delta) and abs(limits.baseline_mean) > 1e-12
                else float("nan")
            )
            lower_is_better = current["metric_name"] == "time_s"
            performance_change_pct = -raw_change_pct if lower_is_better else raw_change_pct

            if not np.isfinite(delta) or not np.isfinite(limits.threshold):
                signal, exceeds = "Building baseline", 0
            elif abs(delta) <= limits.threshold:
                signal, exceeds = "Stable", 0
            elif performance_change_pct > 0:
                signal, exceeds = "Improved", 1
            else:
                signal, exceeds = "Declined", 1

            current.update(
                {
                    "baseline_observations": len(prior),
                    "baseline_mean": limits.baseline_mean,
                    "baseline_sd": limits.baseline_sd,
                    "typical_error_estimate": typical_error,
                    "smallest_worthwhile_change": limits.smallest_worthwhile_change,
                    "signal_threshold": limits.threshold,
                    "raw_change": delta,
                    "raw_change_pct": raw_change_pct,
                    "performance_change_pct": performance_change_pct,
                    "change_signal": signal,
                    "exceeds_threshold": exceeds,
                }
            )
            rows.append(current)

    return pd.DataFrame(rows)


def build_movement_summary(movement: pd.DataFrame, athletes: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    numeric_metrics = [
        "knee_flexion_left_deg",
        "knee_flexion_right_deg",
        "hip_flexion_left_deg",
        "hip_flexion_right_deg",
        "trunk_lean_deg",
        "knee_separation_ratio",
        "landing_asymmetry_pct",
        "contact_time_ms",
        "movement_quality_score",
        "pose_confidence",
    ]
    summary = (
        movement.groupby(["date", "athlete_id", "movement_type", "camera_view"], dropna=False)[numeric_metrics]
        .mean()
        .reset_index()
    )
    summary = summary.merge(
        athletes[["athlete_id", "position_group", "role_tier"]], on="athlete_id", how="left"
    )
    summary["movement_flag"] = np.select(
        [
            summary["pose_confidence"] < thresholds["minimum_pose_confidence"],
            summary["movement_quality_score"] < thresholds["discuss_below"],
            summary["movement_quality_score"] < thresholds["monitor_below"],
        ],
        ["Low confidence - review video", "Discuss movement trial", "Monitor movement trial"],
        default="Within recent pattern",
    )
    return summary


def _add_athlete_features(group: pd.DataFrame, analytics: dict, options: FeatureOptions) -> pd.DataFrame:
    """Rolling baselines for one athlete, sorted by date."""
    group = group.sort_values("date").copy()
    window = int(analytics["baseline_window_days"])
    minimum = int(analytics["minimum_baseline_observations"])
    fill_days = int(analytics["test_forward_fill_days"])

    load = group["external_load_au"]
    known_load = load.shift(1) if options.lag_load else load
    group["load_prior_day_au"] = load.shift(1)
    group["load_7d_sum"] = known_load.rolling(7, min_periods=1).sum()
    group["load_7d_mean"] = known_load.rolling(7, min_periods=3).mean()
    group["load_28d_mean"] = known_load.rolling(28, min_periods=7).mean()
    group["exposure_ratio_7d_to_28d"] = group["load_7d_mean"] / group["load_28d_mean"].replace(0, np.nan)

    group["load_z"] = rolling_robust_z(known_load, window, minimum)
    group["sleep_z"] = rolling_robust_z(group["sleep_hours"], window, minimum)
    group["fatigue_z"] = rolling_robust_z(group["fatigue_1_10"], window, minimum)
    group["soreness_z"] = rolling_robust_z(group["soreness_1_10"], window, minimum)

    # The latest jump test stays visible for a few days, then expires.
    tested_today = group["cmj_test_date"] == group["date"]
    carried_date = group["cmj_test_date"].ffill()
    fresh = (group["date"] - carried_date).dt.days <= fill_days
    for column, z_column in [("jump_height_cm", "cmj_z"), ("rsi_mod", "rsi_z")]:
        if options.test_day_baseline:
            # Baseline = previous *tests*. Carried-forward copies are not new data.
            tests = group.loc[tested_today, column]
            z_tests = rolling_robust_z(
                tests,
                int(analytics["test_baseline_sessions"]),
                int(analytics["minimum_test_baseline"]),
            )
            by_date = dict(zip(group.loc[tested_today, "date"], z_tests, strict=True))
            group[z_column] = carried_date.map(by_date).where(fresh)
    for column in CMJ_METRICS:
        carried = carried_date.map(dict(zip(group.loc[tested_today, "date"], group.loc[tested_today, column], strict=True)))
        group[column] = carried.where(fresh)
    group["cmj_test_date"] = carried_date.where(fresh)
    if not options.test_day_baseline:
        group["cmj_z"] = rolling_robust_z(group["jump_height_cm"], window, minimum)
        group["rsi_z"] = rolling_robust_z(group["rsi_mod"], window, minimum)

    group["days_since_cmj"] = (group["date"] - group["cmj_test_date"]).dt.days
    too_old = group["days_since_cmj"] > int(analytics.get("test_signal_max_age_days", fill_days))
    group.loc[too_old, ["cmj_z", "rsi_z"]] = np.nan
    if options.count_complete_observations:
        complete = group["survey_complete"].fillna(0).astype(int)
        group["baseline_observations"] = complete.cumsum().shift(1, fill_value=0)
    else:
        group["baseline_observations"] = np.arange(len(group))
    return group


def build_feature_frame(
    sessions: pd.DataFrame,
    wellness: pd.DataFrame,
    testing_session: pd.DataFrame,
    athletes: pd.DataFrame,
    analytics: dict,
    options: FeatureOptions | None = None,
) -> pd.DataFrame:
    """One row per athlete-day with every baseline-relative feature, no score yet."""
    options = options or FeatureOptions()
    daily = sessions.merge(wellness, on=["date", "athlete_id"], how="left", suffixes=("", "_wellness"))
    daily = daily.merge(
        athletes[["athlete_id", "display_name", "position_group", "role_tier"]], on="athlete_id", how="left"
    )

    cmj = testing_session[
        (testing_session["test_name"] == "CMJ")
        & (testing_session["metric_name"].isin(CMJ_METRICS))
        & (testing_session["side"] == "Bilateral")
    ]
    cmj_pivot = (
        cmj.pivot_table(index=["date", "athlete_id"], columns="metric_name", values="session_mean", aggfunc="mean")
        .reset_index()
        .rename_axis(None, axis=1)
    )
    cmj_pivot["cmj_test_date"] = cmj_pivot["date"]
    daily = daily.merge(cmj_pivot, on=["date", "athlete_id"], how="left")
    daily = daily.sort_values(["athlete_id", "date"])

    groups = [_add_athlete_features(group, analytics, options) for _, group in daily.groupby("athlete_id", sort=False)]
    return pd.concat(groups, ignore_index=True)


def score_frame(features: pd.DataFrame, analytics: dict, method: str | None = None) -> pd.DataFrame:
    """Add the readiness score, status, top factor, confidence and staff note."""
    daily = features.copy()
    method = method or analytics["scoring_method"]
    profile = analytics["scoring_profiles"][method]
    minimum = int(analytics["minimum_baseline_observations"])
    fill_days = int(analytics["test_forward_fill_days"])
    weights = analytics["readiness_weights"]

    scores: list[float] = []
    statuses: list[str] = []
    top_factors: list[str] = []
    penalties: list[float] = []
    for row in daily.to_dict("records"):
        if int(row["baseline_observations"]) < minimum:
            scores.append(float("nan"))
            statuses.append("Building baseline")
            top_factors.append("Insufficient individual history")
            penalties.append(float("nan"))
            continue
        result = readiness_result(
            row,
            weights=weights,
            normal_threshold=float(profile["normal"]),
            monitor_threshold=float(profile["monitor"]),
            method=method,
            points_per_unit=float(profile["points_per_unit"]),
            z_cap=float(analytics["robust_z_cap"]),
        )
        scores.append(result.score)
        statuses.append(result.status)
        top_factors.append(result.top_factor)
        penalties.append(result.weighted_penalty)

    daily["readiness_score"] = scores
    daily["readiness_status"] = statuses
    daily["top_contributing_factor"] = top_factors
    daily["weighted_penalty"] = penalties

    wellness_complete = daily["survey_complete"].fillna(0).astype(int).eq(1)
    recent_test = daily["days_since_cmj"].between(0, 3, inclusive="both")
    usable_test = daily["days_since_cmj"].between(0, fill_days, inclusive="both")
    daily["data_confidence"] = np.select(
        [wellness_complete & recent_test, wellness_complete & usable_test],
        ["High", "Medium"],
        default="Low",
    )
    daily["action_note"] = np.select(
        [
            daily["readiness_status"] == "Discuss",
            daily["readiness_status"] == "Monitor",
            daily["readiness_status"] == "Building baseline",
        ],
        [
            "Review components with performance staff and athlete; do not automate clearance.",
            "Check trend, context, and planned exposure before the session.",
            "Continue standardized collection before interpreting deviations.",
        ],
        default="No material deviation from the athlete's recent pattern.",
    )
    return daily


def build_daily_status(
    sessions: pd.DataFrame,
    wellness: pd.DataFrame,
    testing_session: pd.DataFrame,
    athletes: pd.DataFrame,
    config: dict,
    options: FeatureOptions | None = None,
) -> pd.DataFrame:
    analytics = config["analytics"]
    features = build_feature_frame(sessions, wellness, testing_session, athletes, analytics, options)
    return score_frame(features, analytics)


def build_team_daily_summary(daily: pd.DataFrame) -> pd.DataFrame:
    summary = (
        daily.groupby("date")
        .agg(
            athletes_reporting=("athlete_id", "nunique"),
            mean_readiness_score=("readiness_score", "mean"),
            median_readiness_score=("readiness_score", "median"),
            total_external_load_au=("external_load_au", "sum"),
            wellness_completion_pct=("survey_complete", lambda x: x.fillna(0).mean() * 100.0),
        )
        .reset_index()
    )
    counts = (
        daily.pivot_table(index="date", columns="readiness_status", values="athlete_id", aggfunc="count", fill_value=0)
        .reset_index()
    )
    counts.columns.name = None
    for status in STATUS_ORDER:
        if status not in counts.columns:
            counts[status] = 0
    counts = counts.rename(
        columns={
            "Normal": "normal_count",
            "Monitor": "monitor_count",
            "Discuss": "discuss_count",
            "Building baseline": "building_baseline_count",
        }
    )
    return summary.merge(counts, on="date", how="left")


def build_game_readiness(game_performance: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "date",
        "athlete_id",
        "display_name",
        "position_group",
        "role_tier",
        "readiness_score",
        "readiness_status",
        "top_contributing_factor",
        "data_confidence",
        "sleep_hours",
        "fatigue_1_10",
        "soreness_1_10",
        "jump_height_cm",
        "rsi_mod",
        "load_7d_sum",
        "exposure_ratio_7d_to_28d",
    ]
    return game_performance.merge(daily[columns], on=["date", "athlete_id"], how="left")


def build_data_quality_table(named_frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    key_columns = {
        "athletes": ["athlete_id"],
        "schedule": ["game_id"],
        "sessions": ["date", "athlete_id"],
        "wellness": ["date", "athlete_id"],
        "testing_long": ["test_session_id", "metric_name", "trial_number"],
        "movement_trials": ["movement_trial_id"],
        "game_performance": ["game_id", "athlete_id"],
        "daily_status": ["date", "athlete_id"],
    }
    rows: list[dict[str, object]] = []
    for name, frame in named_frames.items():
        keys = [column for column in key_columns.get(name, []) if column in frame.columns]
        null_cells = int(frame[keys].isna().sum().sum()) if keys else int(frame.isna().sum().sum())
        total_cells = len(frame) * max(len(keys), 1)
        duplicate_count = int(frame.duplicated(subset=keys or None).sum()) if len(frame) else 0
        all_cells = max(len(frame) * max(len(frame.columns), 1), 1)
        all_null_cells = int(frame.isna().sum().sum())
        latest = frame["date"].max() if "date" in frame.columns else pd.NaT
        rows.append(
            {
                "dataset": name,
                "row_count": len(frame),
                "column_count": len(frame.columns),
                "key_columns_checked": ", ".join(keys) if keys else "all columns",
                "key_null_cells": null_cells,
                "key_null_pct": null_cells / total_cells * 100.0 if total_cells else 0.0,
                "duplicate_key_rows": duplicate_count,
                "all_null_cells": all_null_cells,
                "all_null_pct": all_null_cells / all_cells * 100.0,
                "latest_record_date": latest.strftime("%Y-%m-%d") if pd.notna(latest) else None,
                "quality_status": "Review" if null_cells > 0 or duplicate_count > 0 else "Pass",
            }
        )
    return pd.DataFrame(rows)


def load_clean(clean_dir: Path = CLEAN_DIR) -> dict[str, pd.DataFrame]:
    """The cleaned source tables. Run `src.quality.cleaning` first."""
    return {
        "athletes": _read_csv(clean_dir / "athletes.csv", ()),
        "schedule": _read_csv(clean_dir / "schedule.csv"),
        "sessions": _read_csv(clean_dir / "sessions.csv"),
        "wellness": _read_csv(clean_dir / "wellness.csv"),
        "testing_long": _read_csv(clean_dir / "testing_long.csv"),
        "movement_trials": _read_csv(clean_dir / "movement_trials.csv"),
        "game_performance": _read_csv(clean_dir / "game_performance.csv"),
    }


def engineer(
    clean_dir: Path = CLEAN_DIR,
    processed_dir: Path = PROCESSED_DIR,
    config_path: Path = CONFIG_DIR / "settings.yaml",
) -> dict[str, pd.DataFrame]:
    config = load_config(config_path)
    processed_dir.mkdir(parents=True, exist_ok=True)
    tables = load_clean(clean_dir)
    validate_sources(tables)

    testing_session, testing_reliability = summarize_testing(tables["testing_long"], tables["athletes"])
    test_change = config["analytics"]["test_change"]
    testing_changes = build_test_change_analysis(
        testing_session,
        max_sessions=int(test_change["baseline_max_sessions"]),
        min_sessions=int(test_change["minimum_sessions"]),
        max_age_days=int(test_change["maximum_age_days"]),
        prediction_level=float(test_change["prediction_level"]),
    )
    movement_summary = build_movement_summary(
        tables["movement_trials"], tables["athletes"], config["analytics"]["movement"]
    )
    daily_status = build_daily_status(tables["sessions"], tables["wellness"], testing_session, tables["athletes"], config)
    team_daily = build_team_daily_summary(daily_status)
    game_readiness = build_game_readiness(tables["game_performance"], daily_status)

    outputs = {
        "testing_session_summary.csv": testing_session,
        "testing_reliability.csv": testing_reliability,
        "testing_change_analysis.csv": testing_changes,
        "movement_session_summary.csv": movement_summary,
        "daily_status.csv": daily_status,
        "team_daily_summary.csv": team_daily,
        "game_readiness.csv": game_readiness,
    }
    outputs["data_quality.csv"] = build_data_quality_table(
        {
            "athletes": tables["athletes"],
            "schedule": tables["schedule"],
            "sessions": tables["sessions"],
            "wellness": tables["wellness"],
            "testing_long": tables["testing_long"],
            "movement_trials": tables["movement_trials"],
            "game_performance": tables["game_performance"],
            "daily_status": daily_status,
        }
    )

    for name, frame in outputs.items():
        _write_csv(frame, processed_dir / name)
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(description="Build performance-intelligence analytical marts.")
    parser.add_argument("--clean-dir", type=Path, default=CLEAN_DIR)
    parser.add_argument("--processed-dir", type=Path, default=PROCESSED_DIR)
    parser.add_argument("--config", type=Path, default=CONFIG_DIR / "settings.yaml")
    args = parser.parse_args()
    outputs = engineer(args.clean_dir, args.processed_dir, args.config)
    print("Built analytical marts:")
    for name, frame in outputs.items():
        print(f"  {name}: {len(frame):,} rows")


if __name__ == "__main__":
    main()
