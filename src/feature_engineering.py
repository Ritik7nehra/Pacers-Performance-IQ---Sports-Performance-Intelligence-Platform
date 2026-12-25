from __future__ import annotations

import argparse
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
import yaml

from src.metrics import coefficient_of_variation, readiness_result, rolling_robust_z
from src.paths import CONFIG_DIR, PROCESSED_DIR, RAW_DIR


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
    group_cols = ["test_session_id", "date", "athlete_id", "test_name", "metric_name", "side", "unit", "device"]
    session = (
        testing.groupby(group_cols, dropna=False)["value"]
        .agg(session_mean="mean", session_sd="std", trial_count="count", session_min="min", session_max="max")
        .reset_index()
    )
    session["session_cv_pct"] = session.apply(
        lambda row: coefficient_of_variation(
            testing.loc[
                (testing["test_session_id"] == row["test_session_id"])
                & (testing["metric_name"] == row["metric_name"]),
                "value",
            ].to_numpy()
        ),
        axis=1,
    )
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


def build_test_change_analysis(session: pd.DataFrame, baseline_days: int = 28) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    group_columns = ["athlete_id", "test_name", "metric_name", "side"]

    for keys, group in session.groupby(group_columns, dropna=False):
        group = group.sort_values("date").reset_index(drop=True)
        for _, current in group.iterrows():
            prior = group[
                (group["date"] < current["date"])
                & (group["date"] >= current["date"] - pd.Timedelta(days=baseline_days))
            ]
            baseline_mean = float(prior["session_mean"].mean()) if len(prior) >= 3 else float("nan")
            baseline_sd = float(prior["session_mean"].std(ddof=1)) if len(prior) >= 3 else float("nan")
            typical_error = float(prior["session_sd"].median()) if len(prior) >= 3 else float("nan")
            delta = float(current["session_mean"] - baseline_mean) if np.isfinite(baseline_mean) else float("nan")
            raw_change_pct = delta / abs(baseline_mean) * 100.0 if np.isfinite(delta) and abs(baseline_mean) > 1e-12 else float("nan")
            lower_is_better = current["metric_name"] == "time_s"
            performance_change_pct = -raw_change_pct if lower_is_better else raw_change_pct
            swc = 0.2 * baseline_sd if np.isfinite(baseline_sd) else float("nan")
            threshold_values = [value for value in [typical_error, swc] if np.isfinite(value)]
            signal_threshold = max(threshold_values) if threshold_values else float("nan")

            if not np.isfinite(delta) or not np.isfinite(signal_threshold):
                signal = "Building baseline"
                exceeds_threshold = 0
            elif abs(delta) <= signal_threshold:
                signal = "Stable"
                exceeds_threshold = 0
            elif performance_change_pct > 0:
                signal = "Improved"
                exceeds_threshold = 1
            else:
                signal = "Declined"
                exceeds_threshold = 1

            output = current.to_dict()
            output.update(
                {
                    "baseline_observations_28d": int(len(prior)),
                    "baseline_mean_28d": baseline_mean,
                    "baseline_sd_28d": baseline_sd,
                    "typical_error_estimate": typical_error,
                    "smallest_worthwhile_change_demo": swc,
                    "signal_threshold": signal_threshold,
                    "raw_change": delta,
                    "raw_change_pct": raw_change_pct,
                    "performance_change_pct": performance_change_pct,
                    "change_signal": signal,
                    "exceeds_demo_threshold": exceeds_threshold,
                }
            )
            rows.append(output)

    return pd.DataFrame(rows)


def build_movement_summary(movement: pd.DataFrame, athletes: pd.DataFrame) -> pd.DataFrame:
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
            summary["pose_confidence"] < 0.80,
            summary["movement_quality_score"] < 70,
            summary["movement_quality_score"] < 82,
        ],
        ["Low confidence - review video", "Discuss movement trial", "Monitor movement trial"],
        default="Within recent pattern",
    )
    return summary


def _add_group_rolling_features(group: pd.DataFrame, baseline_window: int, min_observations: int) -> pd.DataFrame:
    group = group.sort_values("date").copy()
    group["load_7d_sum"] = group["external_load_au"].rolling(7, min_periods=1).sum()
    group["load_28d_mean"] = group["external_load_au"].rolling(28, min_periods=7).mean()
    group["load_7d_mean"] = group["external_load_au"].rolling(7, min_periods=3).mean()
    group["exposure_ratio_7d_to_28d"] = group["load_7d_mean"] / group["load_28d_mean"].replace(0, np.nan)

    group["load_z"] = rolling_robust_z(group["external_load_au"], baseline_window, min_observations)
    group["sleep_z"] = rolling_robust_z(group["sleep_hours"], baseline_window, min_observations)
    group["fatigue_z"] = rolling_robust_z(group["fatigue_1_10"], baseline_window, min_observations)
    group["soreness_z"] = rolling_robust_z(group["soreness_1_10"], baseline_window, min_observations)
    group["cmj_z"] = rolling_robust_z(group["jump_height_cm"], baseline_window, min_observations)
    group["rsi_z"] = rolling_robust_z(group["rsi_mod"], baseline_window, min_observations)
    group["baseline_observations"] = np.arange(len(group))
    return group


def build_daily_status(
    sessions: pd.DataFrame,
    wellness: pd.DataFrame,
    testing_session: pd.DataFrame,
    athletes: pd.DataFrame,
    config: dict,
) -> pd.DataFrame:
    analytics = config["analytics"]
    baseline_window = int(analytics["baseline_window_days"])
    min_observations = int(analytics["minimum_baseline_observations"])
    fill_days = int(analytics["test_forward_fill_days"])
    thresholds = analytics["score_thresholds"]
    weights = analytics["readiness_weights"]

    daily = sessions.merge(wellness, on=["date", "athlete_id"], how="left", suffixes=("", "_wellness"))
    daily = daily.merge(
        athletes[["athlete_id", "display_name", "position_group", "role_tier"]], on="athlete_id", how="left"
    )

    cmj = testing_session[
        (testing_session["test_name"] == "CMJ")
        & (testing_session["metric_name"].isin(["jump_height_cm", "rsi_mod", "peak_power_w_per_kg"]))
        & (testing_session["side"] == "Bilateral")
    ].copy()
    cmj_pivot = (
        cmj.pivot_table(
            index=["date", "athlete_id"],
            columns="metric_name",
            values="session_mean",
            aggfunc="mean",
        )
        .reset_index()
        .rename_axis(None, axis=1)
    )
    cmj_pivot["cmj_test_date"] = cmj_pivot["date"]
    daily = daily.merge(cmj_pivot, on=["date", "athlete_id"], how="left")
    daily = daily.sort_values(["athlete_id", "date"])

    for column in ["jump_height_cm", "rsi_mod", "peak_power_w_per_kg", "cmj_test_date"]:
        daily[column] = daily.groupby("athlete_id", group_keys=False)[column].ffill(limit=fill_days)
    daily["days_since_cmj"] = (daily["date"] - pd.to_datetime(daily["cmj_test_date"])).dt.days
    stale_mask = daily["days_since_cmj"] > fill_days
    daily.loc[stale_mask, ["jump_height_cm", "rsi_mod", "peak_power_w_per_kg"]] = np.nan

    feature_groups: list[pd.DataFrame] = []
    for _, group in daily.groupby("athlete_id", sort=False):
        feature_groups.append(_add_group_rolling_features(group, baseline_window, min_observations))
    daily = pd.concat(feature_groups, ignore_index=True)

    readiness_scores: list[float] = []
    statuses: list[str] = []
    top_factors: list[str] = []
    penalties: list[float] = []
    for row in daily.to_dict("records"):
        if int(row["baseline_observations"]) < min_observations:
            readiness_scores.append(float("nan"))
            statuses.append("Building baseline")
            top_factors.append("Insufficient individual history")
            penalties.append(float("nan"))
            continue
        result = readiness_result(
            row,
            weights=weights,
            normal_threshold=float(thresholds["normal"]),
            monitor_threshold=float(thresholds["monitor"]),
        )
        readiness_scores.append(result.score)
        statuses.append(result.status)
        top_factors.append(result.top_factor)
        penalties.append(result.weighted_penalty)

    daily["readiness_score"] = readiness_scores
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
    for status in ["Normal", "Monitor", "Discuss", "Building baseline"]:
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
        "athletes_raw": ["athlete_id", "position_group"],
        "schedule_raw": ["game_id", "date"],
        "sessions_raw": ["date", "athlete_id", "external_load_au"],
        "wellness_raw": ["date", "athlete_id", "survey_complete"],
        "testing_raw": ["test_session_id", "metric_name", "trial_number"],
        "movement_raw": ["movement_trial_id"],
        "games_raw": ["game_id", "athlete_id"],
        "daily_status": ["date", "athlete_id", "readiness_status"],
    }
    rows: list[dict[str, object]] = []
    for name, frame in named_frames.items():
        keys = [column for column in key_columns.get(name, []) if column in frame.columns]
        null_cells = int(frame[keys].isna().sum().sum()) if keys else int(frame.isna().sum().sum())
        total_cells = len(frame) * max(len(keys), 1)
        duplicate_count = int(frame.duplicated(subset=keys if keys else None).sum()) if len(frame) else 0
        all_cells = max(len(frame) * max(len(frame.columns), 1), 1)
        all_null_cells = int(frame.isna().sum().sum())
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
                "quality_status": "Review" if null_cells > 0 or duplicate_count > 0 else "Pass",
            }
        )
    return pd.DataFrame(rows)


def engineer(
    raw_dir: Path = RAW_DIR,
    processed_dir: Path = PROCESSED_DIR,
    config_path: Path = CONFIG_DIR / "settings.yaml",
) -> dict[str, pd.DataFrame]:
    config = yaml.safe_load(config_path.read_text())
    processed_dir.mkdir(parents=True, exist_ok=True)

    athletes = _read_csv(raw_dir / "athletes.csv", ())
    schedule = _read_csv(raw_dir / "schedule.csv")
    sessions = _read_csv(raw_dir / "sessions.csv")
    wellness = _read_csv(raw_dir / "wellness.csv")
    testing = _read_csv(raw_dir / "testing_long.csv")
    movement = _read_csv(raw_dir / "movement_trials.csv")
    games = _read_csv(raw_dir / "game_performance.csv")

    testing_session, testing_reliability = summarize_testing(testing, athletes)
    testing_changes = build_test_change_analysis(
        testing_session, baseline_days=int(config["analytics"]["baseline_window_days"])
    )
    movement_summary = build_movement_summary(movement, athletes)
    daily_status = build_daily_status(sessions, wellness, testing_session, athletes, config)
    team_daily = build_team_daily_summary(daily_status)
    game_readiness = build_game_readiness(games, daily_status)

    outputs = {
        "testing_session_summary.csv": testing_session,
        "testing_reliability.csv": testing_reliability,
        "testing_change_analysis.csv": testing_changes,
        "movement_session_summary.csv": movement_summary,
        "daily_status.csv": daily_status,
        "team_daily_summary.csv": team_daily,
        "game_readiness.csv": game_readiness,
    }

    quality = build_data_quality_table(
        {
            "athletes_raw": athletes,
            "schedule_raw": schedule,
            "sessions_raw": sessions,
            "wellness_raw": wellness,
            "testing_raw": testing,
            "movement_raw": movement,
            "games_raw": games,
            "daily_status": daily_status,
        }
    )
    outputs["data_quality.csv"] = quality

    for name, frame in outputs.items():
        _write_csv(frame, processed_dir / name)
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(description="Build performance-intelligence analytical marts.")
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--processed-dir", type=Path, default=PROCESSED_DIR)
    parser.add_argument("--config", type=Path, default=CONFIG_DIR / "settings.yaml")
    args = parser.parse_args()
    outputs = engineer(args.raw_dir, args.processed_dir, args.config)
    print("Built analytical marts:")
    for name, frame in outputs.items():
        print(f"  {name}: {len(frame):,} rows")


if __name__ == "__main__":
    main()
