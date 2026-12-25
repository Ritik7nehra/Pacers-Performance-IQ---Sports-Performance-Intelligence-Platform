"""Write the star schema that the Power BI semantic model in powerbi/ loads."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.build_warehouse import build_date_dimension
from src.paths import CLEAN_DIR, PROCESSED_DIR, REPORTS_DIR

# table name -> columns, in the order the semantic model declares them.
TABLES: dict[str, list[str]] = {
    "dim_athlete": ["athlete_id", "display_name", "position_group", "role_tier", "dominant_side", "height_cm", "mass_kg"],
    "dim_date": ["date", "year", "month", "month_name", "iso_week", "day_of_week", "day_name", "is_game_day"],
    "fct_daily_readiness": [
        "date", "athlete_id", "session_type", "readiness_score", "readiness_status", "top_contributing_factor",
        "data_confidence", "sleep_hours", "fatigue_1_10", "soreness_1_10", "survey_complete", "external_load_au",
        "load_7d_sum", "jump_height_cm",
    ],
    "fct_test_change": [
        "date", "athlete_id", "test_name", "metric_name", "side", "session_mean", "baseline_mean",
        "performance_change_pct", "change_signal", "exceeds_threshold",
    ],
    "fct_player_game": [
        "game_id", "date", "athlete_id", "location", "minutes", "points", "assists", "rebounds", "turnovers",
        "efg_pct", "performance_index_per36", "readiness_score", "readiness_status",
    ],
    "alert_quality": ["method", "label", "average_precision", "recall", "precision", "false_alerts_per_athlete_week"],
}


def export(
    processed_dir: Path = PROCESSED_DIR,
    clean_dir: Path = CLEAN_DIR,
    reports_dir: Path = REPORTS_DIR,
    output_dir: Path | None = None,
) -> Path:
    output_dir = output_dir or reports_dir / "powerbi"
    output_dir.mkdir(parents=True, exist_ok=True)
    daily = pd.read_csv(processed_dir / "daily_status.csv")
    schedule = pd.read_csv(clean_dir / "schedule.csv")
    sources = {
        "dim_athlete": pd.read_csv(clean_dir / "athletes.csv"),
        "dim_date": build_date_dimension(daily["date"], schedule["date"]),
        "fct_daily_readiness": daily,
        "fct_test_change": pd.read_csv(processed_dir / "testing_change_analysis.csv"),
        "fct_player_game": pd.read_csv(processed_dir / "game_readiness.csv"),
    }
    comparison = reports_dir / "alert_quality" / "method_comparison.csv"
    if comparison.exists():
        sources["alert_quality"] = pd.read_csv(comparison)
    for name, frame in sources.items():
        frame[TABLES[name]].round(6).to_csv(output_dir / f"{name}.csv", index=False)
    return output_dir


if __name__ == "__main__":
    print(export())
