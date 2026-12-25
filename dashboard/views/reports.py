import io
import zipfile

import streamlit as st

from data import needs_analysis, report_bytes
from src.paths import REPORTS_DIR

st.title("Reports")
if not (REPORTS_DIR / "EXECUTIVE_SUMMARY.md").exists():
    needs_analysis()

for label, relative, mime in [
    ("Morning report (PDF)", "morning_report.pdf", "application/pdf"),
    ("Staff workbook (Excel)", "performance_workbook.xlsx",
     "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ("Executive summary (Markdown)", "EXECUTIVE_SUMMARY.md", "text/markdown"),
    ("Weekly report (Markdown)", "WEEKLY_REPORT.md", "text/markdown"),
]:
    content = report_bytes(relative)
    if content:
        st.download_button(label, content, relative, mime, key=relative)

archive = io.BytesIO()
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
    for path in sorted((REPORTS_DIR / "powerbi").glob("*.csv")):
        bundle.write(path, path.name)
st.download_button("Power BI tables (zip)", archive.getvalue(), "powerbi_tables.zip", "application/zip")

st.divider()
st.markdown((REPORTS_DIR / "EXECUTIVE_SUMMARY.md").read_text(encoding="utf-8"))
