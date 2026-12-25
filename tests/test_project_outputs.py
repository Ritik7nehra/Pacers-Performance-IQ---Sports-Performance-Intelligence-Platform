from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]


def test_synthetic_source_keys_are_valid() -> None:
    athletes = pd.read_csv(ROOT / "data/raw/athletes.csv")
    sessions = pd.read_csv(ROOT / "data/raw/sessions.csv")
    tests = pd.read_csv(ROOT / "data/raw/testing_long.csv")
    movement = pd.read_csv(ROOT / "data/raw/movement_trials.csv")
    games = pd.read_csv(ROOT / "data/raw/game_performance.csv")

    assert athletes["athlete_id"].is_unique
    assert sessions["session_id"].is_unique
    assert not tests.duplicated(["test_session_id", "metric_name", "trial_number"]).any()
    assert movement["movement_trial_id"].is_unique
    assert not games.duplicated(["game_id", "athlete_id"]).any()
    assert athletes["data_classification"].eq("synthetic_deidentified_demo").all()


def test_daily_status_has_valid_ranges_and_auditable_fields() -> None:
    daily = pd.read_csv(ROOT / "data/processed/daily_status.csv")
    scored = daily[daily["readiness_score"].notna()]

    assert scored["readiness_score"].between(0, 100).all()
    assert scored["readiness_status"].isin(["Normal", "Monitor", "Discuss"]).all()
    assert daily["top_contributing_factor"].notna().all()
    assert daily["data_confidence"].isin(["High", "Medium", "Low"]).all()
    assert (daily["readiness_status"] == "Building baseline").any()
    assert (daily["readiness_status"] == "Discuss").any()


def test_warehouse_views_return_staff_outputs() -> None:
    database = ROOT / "warehouse.sqlite"
    assert database.exists()
    with sqlite3.connect(database) as connection:
        latest = pd.read_sql_query("SELECT * FROM vw_latest_team_status", connection)
        queue = pd.read_sql_query("SELECT * FROM vw_staff_action_queue", connection)
        catalog = pd.read_sql_query("SELECT * FROM meta_data_catalog", connection)

    assert len(latest) == 15
    assert set(queue["readiness_status"]).issubset({"Monitor", "Discuss"})
    assert len(catalog) >= 10


def test_standalone_dashboard_was_exported() -> None:
    dashboard = ROOT / "outputs/pacers_performance_iq_demo.html"
    assert dashboard.exists()
    text = dashboard.read_text(encoding="utf-8")
    assert "Pacers Performance IQ" in text
    assert "synthetic-data demonstration" in text
    assert "Interpretation guardrails" in text
