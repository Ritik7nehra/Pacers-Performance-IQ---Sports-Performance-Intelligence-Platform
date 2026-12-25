from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import pandas as pd

from src.paths import DATABASE_PATH, PROCESSED_DIR, RAW_DIR, SQL_DIR


TABLE_MAP: dict[str, tuple[Path, str]] = {
    "dim_athlete": (RAW_DIR / "athletes.csv", "raw"),
    "dim_game": (RAW_DIR / "schedule.csv", "raw"),
    "fact_session": (RAW_DIR / "sessions.csv", "raw"),
    "fact_wellness": (RAW_DIR / "wellness.csv", "raw"),
    "fact_test_trial": (RAW_DIR / "testing_long.csv", "raw"),
    "fact_movement_trial": (RAW_DIR / "movement_trials.csv", "raw"),
    "fact_game_performance": (RAW_DIR / "game_performance.csv", "raw"),
    "mart_test_session": (PROCESSED_DIR / "testing_session_summary.csv", "processed"),
    "mart_test_reliability": (PROCESSED_DIR / "testing_reliability.csv", "processed"),
    "mart_test_change": (PROCESSED_DIR / "testing_change_analysis.csv", "processed"),
    "mart_movement_session": (PROCESSED_DIR / "movement_session_summary.csv", "processed"),
    "mart_daily_status": (PROCESSED_DIR / "daily_status.csv", "processed"),
    "mart_team_daily": (PROCESSED_DIR / "team_daily_summary.csv", "processed"),
    "mart_game_readiness": (PROCESSED_DIR / "game_readiness.csv", "processed"),
    "audit_data_quality": (PROCESSED_DIR / "data_quality.csv", "processed"),
}


def build_database(database_path: Path = DATABASE_PATH) -> None:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    if database_path.exists():
        database_path.unlink()

    with sqlite3.connect(database_path) as connection:
        connection.execute("PRAGMA foreign_keys = ON;")
        connection.execute("PRAGMA journal_mode = WAL;")
        catalog_rows: list[dict[str, object]] = []

        for table_name, (csv_path, layer) in TABLE_MAP.items():
            if not csv_path.exists():
                raise FileNotFoundError(f"Required input is missing: {csv_path}")
            frame = pd.read_csv(csv_path)
            frame.to_sql(table_name, connection, index=False, if_exists="replace")
            catalog_rows.append(
                {
                    "table_name": table_name,
                    "layer": layer,
                    "source_file": str(csv_path.relative_to(csv_path.parents[2])),
                    "row_count": len(frame),
                    "column_count": len(frame.columns),
                }
            )

        pd.DataFrame(catalog_rows).to_sql("meta_data_catalog", connection, index=False, if_exists="replace")

        indexes = [
            "CREATE INDEX idx_session_athlete_date ON fact_session(athlete_id, date);",
            "CREATE INDEX idx_wellness_athlete_date ON fact_wellness(athlete_id, date);",
            "CREATE INDEX idx_test_athlete_date ON fact_test_trial(athlete_id, date);",
            "CREATE INDEX idx_movement_athlete_date ON fact_movement_trial(athlete_id, date);",
            "CREATE INDEX idx_game_perf_athlete_date ON fact_game_performance(athlete_id, date);",
            "CREATE INDEX idx_daily_status_athlete_date ON mart_daily_status(athlete_id, date);",
            "CREATE INDEX idx_game_readiness_athlete_date ON mart_game_readiness(athlete_id, date);",
        ]
        for statement in indexes:
            connection.execute(statement)

        connection.executescript((SQL_DIR / "02_views.sql").read_text())
        connection.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the SQLite performance-intelligence warehouse.")
    parser.add_argument("--database", type=Path, default=DATABASE_PATH)
    args = parser.parse_args()
    build_database(args.database)
    with sqlite3.connect(args.database) as connection:
        tables = pd.read_sql_query(
            "SELECT table_name, layer, row_count, column_count FROM meta_data_catalog ORDER BY layer, table_name",
            connection,
        )
    print(f"Built warehouse: {args.database}")
    print(tables.to_string(index=False))


if __name__ == "__main__":
    main()
