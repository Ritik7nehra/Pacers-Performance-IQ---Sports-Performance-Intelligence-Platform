"""Pacers Performance IQ dashboard. Run with: streamlit run dashboard/app.py"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for location in (ROOT, Path(__file__).resolve().parent):
    if str(location) not in sys.path:
        sys.path.insert(0, str(location))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from data import build_data, query  # noqa: E402
from src.paths import DATABASE_PATH  # noqa: E402
from src.reporting import theme  # noqa: E402

st.set_page_config(page_title="Pacers Performance IQ", page_icon="🏀", layout="wide")
st.markdown(
    f"""
<style>
    .block-container {{ padding-top: 2.2rem; padding-bottom: 2.5rem; max-width: 1400px; }}
    div[data-testid="stMetric"] {{ border-top: 3px solid {theme.ACCENT}; padding-top: 8px; }}
</style>
""",
    unsafe_allow_html=True,
)

if not DATABASE_PATH.exists():
    try:
        build_data()
    except subprocess.CalledProcessError:
        st.error("Building the data failed. Run `python -m src.run_pipeline` from the project root to see why.")
        st.stop()

span = query("SELECT MIN(date) AS first, MAX(date) AS last FROM mart_daily_status")
first, last = (pd.to_datetime(span.loc[0, column]).date() for column in ("first", "last"))

pages = {
    "Daily work": [
        st.Page("views/morning.py", title="Morning board", default=True),
        st.Page("views/athlete.py", title="Athlete 360"),
        st.Page("views/testing.py", title="Testing lab"),
        st.Page("views/movement.py", title="Movement"),
        st.Page("views/performance.py", title="Performance bridge"),
    ],
    "Analysis": [
        st.Page("views/alert_quality.py", title="Alert quality"),
        st.Page("views/statistics.py", title="Statistics and forecasting"),
        st.Page("views/sql_workbench.py", title="SQL workbench"),
    ],
    "Operations": [
        st.Page("views/data_quality.py", title="Data quality"),
        st.Page("views/reports.py", title="Reports"),
    ],
}
page = st.navigation(pages)

with st.sidebar:
    st.date_input("Staff review date", value=last, min_value=first, max_value=last, key="review_date")
    st.caption("Unofficial portfolio demonstration using synthetic athlete data. Not affiliated with any team.")
    st.caption("A flag starts a conversation. It is not a medical, participation or return-to-play decision.")

page.run()
