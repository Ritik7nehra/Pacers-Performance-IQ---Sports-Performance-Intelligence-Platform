from __future__ import annotations

import argparse
import re
import sqlite3
from pathlib import Path

import pandas as pd

from src.paths import DATABASE_PATH


def normalize_columns(columns: list[str]) -> list[str]:
    normalized: list[str] = []
    for column in columns:
        value = re.sub(r"[^a-z0-9]+", "_", column.strip().lower()).strip("_")
        normalized.append(value)
    return normalized


def import_csv(
    csv_path: Path,
    database_path: Path = DATABASE_PATH,
    table_name: str = "public_team_game",
    team_column: str | None = None,
    team_value: str | None = None,
) -> int:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table_name):
        raise ValueError("Table name may contain only letters, numbers, and underscores.")
    frame = pd.read_csv(csv_path)
    frame.columns = normalize_columns(frame.columns.tolist())

    if team_column:
        normalized_team_column = normalize_columns([team_column])[0]
        if normalized_team_column not in frame.columns:
            raise ValueError(f"Team column not found after normalization: {normalized_team_column}")
        if team_value is None:
            raise ValueError("--team-value is required when --team-column is used.")
        frame = frame[frame[normalized_team_column].astype(str) == team_value].copy()

    date_candidates = [column for column in frame.columns if column in {"date", "game_date", "game_date_est"}]
    if not date_candidates:
        raise ValueError("The CSV must contain a date-like column such as Date, GAME_DATE, or GAME_DATE_EST.")
    date_column = date_candidates[0]
    frame[date_column] = pd.to_datetime(frame[date_column], errors="coerce").dt.strftime("%Y-%m-%d")
    frame["source_classification"] = "public_game_data_user_supplied"
    frame["source_file"] = csv_path.name

    with sqlite3.connect(database_path) as connection:
        frame.to_sql(table_name, connection, index=False, if_exists="replace")
        connection.execute(f"CREATE INDEX IF NOT EXISTS idx_{table_name}_date ON {table_name}({date_column})")
        connection.execute(
            """
            INSERT INTO meta_data_catalog(table_name, layer, source_file, row_count, column_count)
            VALUES (?, 'public', ?, ?, ?)
            """,
            (table_name, csv_path.name, len(frame), len(frame.columns)),
        )
        connection.commit()
    return len(frame)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import a user-exported public game CSV into the portfolio warehouse."
    )
    parser.add_argument("csv_path", type=Path)
    parser.add_argument("--database", type=Path, default=DATABASE_PATH)
    parser.add_argument("--table-name", default="public_team_game")
    parser.add_argument("--team-column")
    parser.add_argument("--team-value")
    args = parser.parse_args()
    rows = import_csv(
        args.csv_path,
        args.database,
        args.table_name,
        args.team_column,
        args.team_value,
    )
    print(f"Imported {rows:,} public rows into {args.table_name}.")


if __name__ == "__main__":
    main()
