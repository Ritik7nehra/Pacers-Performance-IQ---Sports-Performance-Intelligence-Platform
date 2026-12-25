from pathlib import Path

import pandas as pd
import streamlit as st
from notes import metric_notes

from data import query
from src.feature_engineering import load_clean
from src.paths import CLEAN_DIR, QUALITY_DIR
from src.quality.contracts import validate_sources

st.title("Data quality")
st.caption("The synthetic source files are deliberately imperfect. Cleaning fixes what has one safe meaning, "
           "rejects the rest and logs both.")
metric_notes("Data quality")


@st.cache_data(show_spinner="Checking data contracts…")
def contract_results(clean_dir: str, modified: float) -> pd.DataFrame:
    frames = load_clean(Path(clean_dir))
    return pd.DataFrame([vars(result) for result in validate_sources(frames, raise_on_failure=False)])


def quality_file(name: str) -> pd.DataFrame | None:
    path = QUALITY_DIR / name
    return pd.read_csv(path) if path.exists() else None


summary = quality_file("cleaning_summary.csv")
rejected = quality_file("rejected_rows.csv")
corrections = quality_file("corrections.csv")

if summary is None or rejected is None or corrections is None:
    st.info("No cleaning records found. Run `python -m src.run_pipeline`.")
else:
    totals = st.columns(4)
    totals[0].metric("Rows received", f"{summary['rows_received'].sum():,}")
    totals[1].metric("Rows rejected", f"{summary['rows_rejected'].sum():,}")
    totals[2].metric("Values corrected", f"{summary['values_corrected'].sum():,}")
    totals[3].metric("Values set to missing", f"{summary['values_set_missing'].sum():,}")

    st.subheader("Cleaning, by source")
    st.dataframe(summary, hide_index=True, width="stretch")

    st.subheader("Rejected rows")
    st.dataframe(pd.crosstab(rejected["reason"], rejected["source"]), width="stretch")
    left, right = st.columns(2)
    source = left.selectbox("Source", ["All", *sorted(rejected["source"].unique())], key="rejected_source")
    reason = right.selectbox("Reason", ["All", *sorted(rejected["reason"].unique())], key="rejected_reason")
    shown = rejected
    if source != "All":
        shown = shown[shown["source"] == source]
    if reason != "All":
        shown = shown[shown["reason"] == reason]
    st.dataframe(shown, hide_index=True, width="stretch", height=260)
    st.download_button("Download rejected rows", rejected.to_csv(index=False), "rejected_rows.csv", "text/csv")

    st.subheader("Values changed")
    st.dataframe(pd.crosstab(corrections["rule"], corrections["source"]), width="stretch")

    history = quality_file("run_history.csv")
    if history is not None:
        st.subheader("Recent cleaning runs")
        runs = history.groupby("run_at", as_index=False)[
            ["rows_received", "rows_rejected", "rows_clean", "values_corrected", "values_set_missing"]
        ].sum()
        st.dataframe(runs.sort_values("run_at", ascending=False).head(10), hide_index=True, width="stretch")

st.subheader("Data contracts on the cleaned tables")
sessions_file = CLEAN_DIR / "sessions.csv"
if sessions_file.exists():
    results = contract_results(str(CLEAN_DIR), sessions_file.stat().st_mtime)
    failed = int((~results["passed"]).sum())
    if failed:
        st.error(f"{failed} data contract check(s) failed.")
    else:
        st.success(f"All {len(results)} data contract checks pass.")
    st.dataframe(results, hide_index=True, width="stretch")
else:
    st.info("The cleaned files are not here, so the contracts cannot be re-run. Run `python -m src.run_pipeline`.")

left, right = st.columns(2)
with left:
    st.subheader("Completeness and duplicates")
    st.dataframe(query("SELECT * FROM audit_data_quality ORDER BY dataset"), hide_index=True, width="stretch")
with right:
    st.subheader("Warehouse catalog")
    st.dataframe(query("SELECT * FROM meta_data_catalog ORDER BY layer, table_name"), hide_index=True, width="stretch")
st.markdown(
    """
**Governance built into the demo**

- Synthetic athlete identifiers only, with explicit source and classification fields.
- Source files are never edited; every rejected row and changed value is logged with its file and line.
- Keys, ranges and cross-table references are enforced on the cleaned tables; the pipeline stops on a failure.
- The simulator's answer key is stored apart and never read by cleaning or scoring.
- No injury probability, diagnosis, clearance or return-to-play output.
"""
)
