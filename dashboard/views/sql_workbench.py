import streamlit as st

from src.analytics.sql_guard import MAX_ROWS, QueryRejected, run_query
from src.paths import DUCKDB_PATH, SQL_DIR

st.title("SQL workbench")
if not DUCKDB_PATH.exists():
    st.info("The DuckDB warehouse is missing. Run `python -m src.run_pipeline` (without `--skip-dbt`).")
    st.stop()

library = {path.stem.split("_", 1)[1].replace("_", " ").capitalize(): path.read_text(encoding="utf-8")
           for path in sorted((SQL_DIR / "analysis").glob("*.sql"))}
choice = st.selectbox("Start from a library query", list(library), key="library_query")
sql = st.text_area("Query (read-only, one SELECT)", value=library[choice], height=300, key=f"sql_{choice}")
if st.button("Run query", type="primary"):
    try:
        rows, truncated = run_query(sql)
    except QueryRejected as error:
        st.error(str(error))
    else:
        st.caption(f"{len(rows):,} rows" + (f" (first {MAX_ROWS:,} shown)" if truncated else ""))
        st.dataframe(rows, hide_index=True, width="stretch")
        st.download_button("Download CSV", rows.to_csv(index=False), "query_result.csv", "text/csv")
tables, _ = run_query("SELECT table_name FROM information_schema.tables WHERE table_schema = 'marts' ORDER BY 1")
st.caption("Tables: " + ", ".join(f"marts.{name}" for name in tables["table_name"]) + ".")
