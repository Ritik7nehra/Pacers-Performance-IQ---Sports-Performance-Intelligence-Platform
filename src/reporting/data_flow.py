"""Publish what the last cleaning run did, and write docs/DATA_FLOW.md from it.

The document is generated so its counts cannot drift from the pipeline. A test
regenerates it and compares it with the committed copy.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.build_warehouse import SOURCE_TABLES
from src.paths import QUALITY_DIR, REPORTS_DIR, ROOT

# What one row means, the dbt models built from the table, and the dashboard pages that show it.
LINEAGE: dict[str, tuple[str, str, str]] = {
    "athletes": ("athlete", "stg_athletes → dim_athlete", "Athlete, Testing, Movement, Performance, SQL"),
    "schedule": ("game", "stg_games → dim_date", "SQL"),
    "sessions": ("athlete and day", "stg_sessions → int_daily_features → fct_daily_readiness",
                 "Morning, Athlete, SQL"),
    "wellness": ("athlete and day", "stg_wellness → int_daily_features → fct_daily_readiness",
                 "Morning, Athlete, SQL"),
    "testing_long": ("test session, metric and trial", "stg_test_trials → int_test_sessions → fct_test_session",
                     "Athlete, Testing, SQL"),
    "movement_trials": ("movement trial", "none", "Athlete, Movement"),
    "game_performance": ("athlete and game", "stg_player_games → fct_player_game", "Performance, SQL"),
}

REASONS = {
    "exact_duplicate": "The same record was sent again with nothing changed.",
    "superseded_version": "A later submission for the same record replaced it.",
    "unknown_athlete": "The athlete ID is not on the roster.",
    "unknown_game": "The game ID is not on the schedule.",
    "unparseable_date": "The date matches none of the known formats, or is not a real day.",
    "date_outside_season": "The date is outside the configured season.",
    "non_numeric_value": "A required number is text.",
    "out_of_range": "A value is impossible and the record cannot be kept without it.",
    "missing_required_value": "A required value is empty.",
    "unknown_category": "A required label is not one of the known values.",
    "unknown_unit": "A length is in a unit other than cm, inches or metres.",
}

RULES = {
    "athlete_id_format": "`p01`, `P-01`, `P1` and padded spaces become `P01`.",
    "date_format": "`MM/DD/YYYY` and `DD-Mon-YYYY` become `YYYY-MM-DD`.",
    "category_label": "Session types are matched ignoring case and spaces.",
    "decimal_comma": "`7,25` becomes `7.25`.",
    "percent_to_fraction": "`52.3%` becomes `0.523`.",
    "minutes_to_hours": "Sleep between 120 and 960 is read as minutes.",
    "unit_to_cm": "Jump distances in inches or metres become centimetres.",
}

DIAGRAM = """```mermaid
flowchart LR
    sim["Simulator<br/>generate_demo_data.py"] --> messy["Source exports<br/>messy_feeds.py"]
    messy --> raw[("data/raw<br/>as received")]
    raw --> cleaning["Cleaning<br/>quality/cleaning.py"]
    cleaning --> records[("data/quality<br/>rejected rows, changes, history")]
    cleaning --> clean[("data/clean")]
    clean --> contracts{"Data contracts"}
    contracts --> marts[("data/processed<br/>feature_engineering.py")]
    clean --> sqlite[("warehouse.sqlite")]
    marts --> sqlite
    clean --> duck[("warehouse.duckdb<br/>dbt models")]
    marts -. "reconciliation tests" .-> duck
    sqlite --> app["Dashboard"]
    duck --> app
    records --> app
    marts --> reports["Excel, PDF, HTML,<br/>Power BI tables"]
```"""


def _table(frame: pd.DataFrame) -> str:
    header = "| " + " | ".join(str(c) for c in frame.columns) + " |"
    divider = "|" + "---|" * len(frame.columns)
    body = ["| " + " | ".join("" if pd.isna(v) else str(v) for v in row) + " |"
            for row in frame.itertuples(index=False)]
    return "\n".join([header, divider, *body])


def summarise(quality_dir: Path = QUALITY_DIR) -> dict[str, pd.DataFrame]:
    """Counts only: stable between runs on the same data, so they can be committed."""
    path = quality_dir / "cleaning_summary.csv"
    if not path.exists():
        raise FileNotFoundError(f"No cleaning records in {quality_dir}. Run `python -m src.run_pipeline`.")
    summary = pd.read_csv(path, dtype={"missing_athlete_days": "Int64"})
    rejected = pd.read_csv(quality_dir / "rejected_rows.csv")
    corrections = pd.read_csv(quality_dir / "corrections.csv")
    return {
        "cleaning_summary": summary,
        "rejected_by_reason": rejected.groupby(["source", "reason"], as_index=False).size()
        .rename(columns={"size": "rows"}),
        "changes_by_rule": corrections.groupby(["source", "rule"], as_index=False).size()
        .rename(columns={"size": "values"}),
    }


def _by_source(counts: pd.DataFrame, label: str, value: str, meanings: dict[str, str]) -> str:
    wide = counts.pivot_table(index=label, columns="source", values=value, aggfunc="sum", fill_value=0)
    wide = wide[[name for name in LINEAGE if name in wide.columns]].astype(int)
    wide["total"] = wide.sum(axis=1)
    wide = wide.sort_values("total", ascending=False, kind="stable").reset_index()
    wide["meaning"] = [meanings.get(key, "") for key in wide[label]]
    return _table(wide)


def render(tables: dict[str, pd.DataFrame]) -> str:
    summary = tables["cleaning_summary"]
    rejected, changes = tables["rejected_by_reason"], tables["changes_by_rule"]
    run = pd.DataFrame(
        {
            "source": summary["source"],
            "files": summary["files"],
            "one row per": [LINEAGE[name][0] for name in summary["source"]],
            "received": summary["rows_received"],
            "rejected": summary["rows_rejected"],
            "clean": summary["rows_clean"],
            "late rows merged": summary["late_rows_merged"],
            "values corrected": summary["values_corrected"],
            "set to missing": summary["values_set_missing"],
            "athlete-days with no record": summary["missing_athlete_days"],
        }
    )
    lineage = pd.DataFrame(
        [
            {
                "clean table": f"`{name}.csv`",
                "SQLite table": f"`{table}`",
                "dbt models": LINEAGE[name][1],
                "dashboard pages": LINEAGE[name][2],
            }
            for table, filename in SOURCE_TABLES.items()
            for name in [filename.removesuffix(".csv")]
        ]
    )
    return f"""# Data flow and lineage

<!-- Generated by src/reporting/data_flow.py. Do not edit: run `python -m src.run_pipeline`. -->

All data is synthetic. No real athlete, team or game is represented. The problems in the source files
are **added on purpose** so the cleaning step can be checked against a known answer. Their frequency
says nothing about how often real feeds fail.

## The path

{DIAGRAM}

| Stage | Where | Rule |
|---|---|---|
| Source files | `data/raw/` | Kept exactly as received. Cleaning never edits them. |
| Clean tables | `data/clean/` | One row per key, one format and unit per column. Data contracts must pass. |
| Quality records | `data/quality/` | Each rejected row with its reason, each changed value, file hashes per run. |
| Marts | `data/processed/` | Daily status, test changes, movement and game summaries. |
| Warehouses | `warehouse.sqlite`, `warehouse.duckdb` | Keys enforced. dbt results are reconciled with pandas. |

The data folders are rebuilt by the pipeline and are not committed. The counts below are also saved in
[`reports/data_quality/`](../reports/data_quality/).

## Last full run

{_table(run)}

## Why rows were rejected

{_by_source(rejected, "reason", "rows", REASONS)}

## What was changed

{_by_source(changes, "rule", "values", RULES)}

## Cleaning rules, in order

1. Read every file as text, so nothing is guessed at load time.
2. Standardise what has one safe meaning (the table above). Every change is logged.
3. Reject rows that cannot be tied to a real athlete, game and day.
4. Impossible values: reject the row if a valid copy of the same record exists. Otherwise blank the
   value if the column may be empty, else reject the row.
5. Count exact re-sends once, then keep the latest version of each record: the latest `submitted_at` for
   surveys, otherwise the later file (the late batch) and line.
6. A survey marked complete without sleep, fatigue or soreness is marked incomplete.

A file that lacks a required column stops the run.

Missing athlete-days are counted and reported. They are never filled in.

## Lineage

{_table(lineage)}

To trace one value: find its file and line in `data/quality/corrections.csv`; a removed row is stored in
full in `data/quality/rejected_rows.csv`; `data/quality/run_manifest.json` holds the SHA-256 of every
input and output of the run.

## Limits

- Every problem added here can be undone or is an extra row, so the clean tables equal the simulator's
  original tables and the published results do not move. Real feeds lose information. The reject and
  set-to-missing rules for that case are unit-tested, but this data set does not exercise them for real
  records.
- The faults and the rules were written for each other. Catching all of them shows the rules work as
  written, not that they would catch whatever a real feed does.
- Slash dates are read month-first. A day-first source would be misread for days 1 to 12.
- Run history is a local file, not a monitoring service: nothing alerts anyone.
"""


def build(reports_dir: Path = REPORTS_DIR, quality_dir: Path = QUALITY_DIR, document: Path | None = None) -> Path:
    tables = summarise(quality_dir)
    folder = reports_dir / "data_quality"
    folder.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_csv(folder / f"{name}.csv", index=False)
    # Only a full run may replace the committed document.
    if document is None:
        document = ROOT / "docs" / "DATA_FLOW.md" if reports_dir == REPORTS_DIR else folder / "DATA_FLOW.md"
    document.write_text(render(tables), encoding="utf-8")
    return document


if __name__ == "__main__":
    print(build())
