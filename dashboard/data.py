"""Cached data access shared by every dashboard page."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pandas as pd
import streamlit as st

from src.config import load_config
from src.paths import DATABASE_PATH, REPORTS_DIR, ROOT


@st.cache_resource(show_spinner="First start: building the synthetic data. This happens once and can take a minute.")
def build_data() -> None:
    """A hosted copy is a bare checkout: build the data and both warehouses on the first visit.

    The resource cache makes visitors who arrive during the build wait for it instead of starting another.
    """
    subprocess.run([sys.executable, "-m", "src.run_pipeline", "--skip-analysis"], cwd=ROOT, check=True)


@st.cache_data(show_spinner=False)
def _query(sql: str, params: tuple, modified: float) -> pd.DataFrame:
    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        frame = pd.read_sql_query(sql, connection, params=params)
    if "date" in frame.columns:
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    return frame


def query(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Parameterised warehouse query; rebuilding the warehouse invalidates the cache."""
    return _query(sql, params, DATABASE_PATH.stat().st_mtime)


def report_csv(relative: str) -> pd.DataFrame | None:
    path = REPORTS_DIR / relative
    return pd.read_csv(path) if path.exists() else None


def report_json(relative: str) -> dict | None:
    path = REPORTS_DIR / relative
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def report_bytes(relative: str) -> bytes | None:
    path: Path = REPORTS_DIR / relative
    return path.read_bytes() if path.exists() else None


def review_date() -> dt.date:
    return st.session_state["review_date"]


def thresholds() -> tuple[float, float]:
    profile = load_config()["analytics"]["scoring_profiles"]["weighted_mean"]
    return float(profile["normal"]), float(profile["monitor"])


def needs_analysis() -> None:
    st.info("This page reads files in `reports/`. Run `python -m src.run_pipeline` to create them.")
    st.stop()
