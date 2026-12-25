"""Load the cleaned source tables and analytical marts into the SQLite warehouse."""

from __future__ import annotations

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

from src.paths import CLEAN_DIR, DATABASE_PATH, PROCESSED_DIR, SQL_DIR

# Order matters: dimensions before the facts that reference them.
SOURCE_TABLES: dict[str, str] = {
    "dim_athlete": "athletes.csv",
    "dim_game": "schedule.csv",
    "fact_session": "sessions.csv",
    "fact_wellness": "wellness.csv",
    "fact_test_trial": "testing_long.csv",
    "fact_movement_trial": "movement_trials.csv",
    "fact_game_performance": "game_performance.csv",
}

MART_TABLES: dict[str, str] = {
    "mart_test_session": "testing_session_summary.csv",
    "mart_test_reliability": "testing_reliability.csv",
    "mart_test_change": "testing_change_analysis.csv",
    "mart_movement_session": "movement_session_summary.csv",
    "mart_daily_status": "daily_status.csv",
    "mart_team_daily": "team_daily_summary.csv",
    "mart_game_readiness": "game_readiness.csv",
    "audit_data_quality": "data_quality.csv",
}


def build_date_dimension(dates: pd.Series, game_dates: pd.Series) -> pd.DataFrame:
    calendar = pd.date_range(pd.to_datetime(dates).min(), pd.to_datetime(dates).max(), freq="D")
    games = set(pd.to_datetime(game_dates))
    return pd.DataFrame(
        {
            "date": calendar.strftime("%Y-%m-%d"),
            "year": calendar.year,
            "month": calendar.month,
            "month_name": calendar.month_name(),
            "iso_week": calendar.isocalendar().week.to_numpy(),
            "day_of_week": calendar.dayofweek + 1,
            "day_name": calendar.day_name(),
            "is_game_day": [int(day in games) for day in calendar],
        }
    )


def _read(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Required input is missing: {path}. Run `python -m src.run_pipeline`.")
    return pd.read_csv(path)


def build_database(
    database_path: Path = DATABASE_PATH,
    clean_dir: Path = CLEAN_DIR,
    processed_dir: Path = PROCESSED_DIR,
) -> None:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = database_path.with_suffix(".building")
    temporary.unlink(missing_ok=True)

    with closing(sqlite3.connect(temporary)) as connection:
        connection.execute("PRAGMA foreign_keys = ON;")
        connection.executescript((SQL_DIR / "01_schema.sql").read_text(encoding="utf-8"))
        catalog: list[dict[str, object]] = []

        def record(table: str, layer: str, source: str, frame: pd.DataFrame) -> None:
            catalog.append(
                {"table_name": table, "layer": layer, "source_file": source,
                 "row_count": len(frame), "column_count": len(frame.columns)}
            )

        sessions = _read(clean_dir / SOURCE_TABLES["fact_session"])
        schedule = _read(clean_dir / SOURCE_TABLES["dim_game"])
        calendar = build_date_dimension(sessions["date"], schedule["date"])
        calendar.to_sql("dim_date", connection, index=False, if_exists="append")
        record("dim_date", "clean", "derived from sessions.csv and schedule.csv", calendar)

        for table, filename in SOURCE_TABLES.items():
            frame = _read(clean_dir / filename)
            frame.to_sql(table, connection, index=False, if_exists="append")
            record(table, "clean", f"data/clean/{filename}", frame)

        for table, filename in MART_TABLES.items():
            frame = _read(processed_dir / filename)
            frame.to_sql(table, connection, index=False, if_exists="replace")
            record(table, "processed", f"data/processed/{filename}", frame)

        pd.DataFrame(catalog).to_sql("meta_data_catalog", connection, index=False, if_exists="replace")
        connection.execute("CREATE INDEX idx_daily_status_athlete_date ON mart_daily_status(athlete_id, date);")
        connection.execute("CREATE INDEX idx_game_readiness_athlete_date ON mart_game_readiness(athlete_id, date);")
        connection.executescript((SQL_DIR / "02_views.sql").read_text(encoding="utf-8"))

        violations = connection.execute("PRAGMA foreign_key_check;").fetchall()
        if violations:
            raise ValueError(f"Foreign key violations: {violations[:5]}")
        connection.commit()

    # Swap in only a fully built database; a failed load leaves the old one intact.
    temporary.replace(database_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the SQLite performance-intelligence warehouse.")
    parser.add_argument("--database", type=Path, default=DATABASE_PATH)
    args = parser.parse_args()
    build_database(args.database)
    with closing(sqlite3.connect(args.database)) as connection:
        tables = pd.read_sql_query(
            "SELECT table_name, layer, row_count, column_count FROM meta_data_catalog ORDER BY layer, table_name",
            connection,
        )
    print(f"Built warehouse: {args.database}")
    print(tables.to_string(index=False))


if __name__ == "__main__":
    main()
