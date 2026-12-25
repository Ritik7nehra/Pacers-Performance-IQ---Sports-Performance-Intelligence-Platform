"""Canonical project locations. Every module imports paths from here."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"
# Source files exactly as received, then the cleaned tables, then the record of what cleaning did.
RAW_DIR = ROOT / "data" / "raw"
CLEAN_DIR = ROOT / "data" / "clean"
QUALITY_DIR = ROOT / "data" / "quality"
PROCESSED_DIR = ROOT / "data" / "processed"
# Simulator answer key. Only src/analytics/alert_evaluation.py may read it.
GROUND_TRUTH_DIR = ROOT / "data" / "ground_truth"
OUTPUT_DIR = ROOT / "outputs"
REPORTS_DIR = ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
SQL_DIR = ROOT / "sql"
DBT_DIR = ROOT / "dbt"
DATABASE_PATH = ROOT / "warehouse.sqlite"
DUCKDB_PATH = ROOT / "warehouse.duckdb"
