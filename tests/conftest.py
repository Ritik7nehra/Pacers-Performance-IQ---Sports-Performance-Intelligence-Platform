"""Shared fixtures. Everything is built in temporary folders, so tests never
depend on (or overwrite) the data files in the repository."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from src.build_warehouse import build_database
from src.config import load_config
from src.feature_engineering import engineer, summarize_testing
from src.generate_demo_data import simulate
from src.messy_feeds import export
from src.paths import DBT_DIR, ROOT
from src.quality.cleaning import clean_sources
from src.run_pipeline import dbt_variables


@pytest.fixture(scope="session")
def config() -> dict:
    return load_config()


@pytest.fixture(scope="session")
def season(config) -> dict:
    """One simulated season in memory."""
    return simulate(config["data"])


@pytest.fixture(scope="session")
def test_sessions(season):
    sessions, _ = summarize_testing(season["testing_long"], season["athletes"])
    return sessions


@pytest.fixture(scope="session")
def pipeline(tmp_path_factory) -> dict[str, Path]:
    """Source files, marts and the SQLite warehouse, built from scratch."""
    base = tmp_path_factory.mktemp("pipeline")
    paths = {
        "base": base,
        "raw": base / "raw",
        "clean": base / "clean",
        "quality": base / "quality",
        "truth": base / "ground_truth",
        "processed": base / "processed",
        "sqlite": base / "warehouse.sqlite",
        "duckdb": base / "warehouse.duckdb",
    }
    export(paths["raw"], truth_dir=paths["truth"])
    clean_sources(paths["raw"], paths["clean"], paths["quality"])
    engineer(paths["clean"], paths["processed"])
    build_database(paths["sqlite"], paths["clean"], paths["processed"])
    return paths


@pytest.fixture(scope="session")
def dbt_build(pipeline, config) -> dict:
    """Run `dbt build` (models and dbt tests) against the temporary files.

    A separate process, as in real use: dbt keeps its DuckDB connection open,
    which would otherwise block the dashboard's read-only connection.
    """
    target = pipeline["base"] / "dbt_target"
    environment = {
        **os.environ,
        "DBT_SEND_ANONYMOUS_USAGE_STATS": "False",
        "PPIQ_DUCKDB_PATH": str(pipeline["duckdb"]),
        "PPIQ_CLEAN_DIR": str(pipeline["clean"]),
        "PPIQ_PROCESSED_DIR": str(pipeline["processed"]),
    }
    completed = subprocess.run(
        [
            sys.executable, "-m", "dbt.cli.main", "build",
            "--project-dir", str(DBT_DIR),
            "--profiles-dir", str(DBT_DIR),
            "--target-path", str(target),
            "--log-path", str(pipeline["base"] / "dbt_logs"),
            "--vars", str(dbt_variables(config)),
        ],
        cwd=ROOT, env=environment, capture_output=True, text=True, timeout=300, check=False,
    )
    report = target / "run_results.json"
    results = json.loads(report.read_text(encoding="utf-8"))["results"] if report.exists() else []
    return {
        "returncode": completed.returncode,
        "output": completed.stdout + completed.stderr,
        "results": results,
        "database": pipeline["duckdb"],
    }
