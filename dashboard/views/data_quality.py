from pathlib import Path

import pandas as pd
import streamlit as st

from data import query
from src.feature_engineering import load_raw
from src.paths import RAW_DIR
from src.quality.contracts import validate_sources

st.title("Data quality")


@st.cache_data(show_spinner="Checking data contracts…")
def contract_results(raw_dir: str, modified: float) -> pd.DataFrame:
    frames = load_raw(Path(raw_dir))
    return pd.DataFrame([vars(result) for result in validate_sources(frames, raise_on_failure=False)])


sessions_file = RAW_DIR / "sessions.csv"
if sessions_file.exists():
    results = contract_results(str(RAW_DIR), sessions_file.stat().st_mtime)
    failed = int((~results["passed"]).sum())
    if failed:
        st.error(f"{failed} data contract check(s) failed.")
    else:
        st.success(f"All {len(results)} data contract checks pass.")
    st.dataframe(results, hide_index=True, width="stretch")
else:
    st.info("The source files are not here, so the contracts cannot be re-run. Run `python -m src.run_pipeline`.")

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
- Keys, ranges and cross-table references are enforced; the pipeline stops on a failure.
- The simulator's answer key is stored apart and never read by the scoring pipeline.
- No injury probability, diagnosis, clearance or return-to-play output.
"""
)
