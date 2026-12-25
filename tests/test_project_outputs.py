"""The files and warehouse views a user actually opens."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing

import pandas as pd
import pytest

from src.build_warehouse import build_database
from src.export_static_dashboard import export_dashboard
from src.paths import REPORTS_DIR


def test_synthetic_source_keys_are_valid(pipeline) -> None:
    clean = pipeline["clean"]
    athletes = pd.read_csv(clean / "athletes.csv")
    tests = pd.read_csv(clean / "testing_long.csv")
    assert athletes["athlete_id"].is_unique
    assert pd.read_csv(clean / "sessions.csv")["session_id"].is_unique
    assert not tests.duplicated(["test_session_id", "metric_name", "trial_number"]).any()
    assert athletes["data_classification"].eq("synthetic_deidentified_demo").all()


def test_daily_status_has_valid_ranges_and_auditable_fields(pipeline) -> None:
    daily = pd.read_csv(pipeline["processed"] / "daily_status.csv")
    scored = daily[daily["readiness_score"].notna()]
    assert scored["readiness_score"].between(0, 100).all()
    assert scored["readiness_status"].isin(["Normal", "Monitor", "Discuss"]).all()
    assert daily["top_contributing_factor"].notna().all()
    assert daily["data_confidence"].isin(["High", "Medium", "Low"]).all()
    assert (daily["readiness_status"] == "Building baseline").any()
    assert (daily["readiness_status"] == "Discuss").any()


def test_warehouse_views_return_staff_outputs(pipeline) -> None:
    with closing(sqlite3.connect(pipeline["sqlite"])) as connection:
        latest = pd.read_sql_query("SELECT * FROM vw_latest_team_status", connection)
        queue = pd.read_sql_query("SELECT * FROM vw_staff_action_queue", connection)
        catalog = pd.read_sql_query("SELECT * FROM meta_data_catalog", connection)
    assert len(latest) == 15
    assert set(queue["readiness_status"]).issubset({"Monitor", "Discuss"})
    assert len(catalog) >= 10


def test_warehouse_enforces_keys(pipeline) -> None:
    with closing(sqlite3.connect(pipeline["sqlite"])) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("INSERT INTO fact_wellness (date, athlete_id) VALUES ('2025-10-01', 'P99')")
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("INSERT INTO dim_athlete SELECT * FROM dim_athlete LIMIT 1")
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_failed_load_keeps_the_previous_warehouse(pipeline, tmp_path) -> None:
    database = tmp_path / "warehouse.sqlite"
    shutil.copy(pipeline["sqlite"], database)
    bad_clean = tmp_path / "clean"
    shutil.copytree(pipeline["clean"], bad_clean)
    wellness = pd.read_csv(bad_clean / "wellness.csv")
    wellness.loc[0, "athlete_id"] = "P99"
    wellness.to_csv(bad_clean / "wellness.csv", index=False)

    before = database.read_bytes()
    with pytest.raises(Exception, match="FOREIGN KEY"):
        build_database(database, bad_clean, pipeline["processed"])
    assert database.read_bytes() == before


def test_standalone_dashboard_is_exported(pipeline, tmp_path) -> None:
    output = export_dashboard(tmp_path / "demo.html", pipeline["processed"], REPORTS_DIR)
    text = output.read_text(encoding="utf-8")
    assert "Pacers Performance IQ" in text
    assert "synthetic-data demonstration" in text
    assert "Interpretation guardrails" in text
