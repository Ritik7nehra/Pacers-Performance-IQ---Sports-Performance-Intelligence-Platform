"""Metric definitions shown on each page, read from docs/KPI_CATALOG.md so there is one wording."""

from __future__ import annotations

import re

import streamlit as st

from src.paths import ROOT

CATALOG = ROOT / "docs" / "KPI_CATALOG.md"
TECHNICAL_COLUMNS = {"Where", "SQL"}  # useful in the repository, noise on a dashboard
LABEL = "What these numbers mean, and what not to use them for"


def catalog_section(heading: str) -> tuple[list[dict[str, str]], list[str]]:
    """The table rows and the remarks under one "## heading" of the KPI list."""
    text = CATALOG.read_text(encoding="utf-8")
    match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if match is None:
        raise KeyError(f"No section '{heading}' in {CATALOG.name}")
    body = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", match.group(1))  # links point into the repository

    def cells(line: str) -> list[str]:
        return [cell.strip() for cell in line.strip("|").split("|")]

    table = [line for line in body.splitlines() if line.startswith("|")]
    rows = [dict(zip(cells(table[0]), cells(line), strict=True)) for line in table[2:]]
    remarks = [block.strip() for block in body.split("\n\n")
               if block.strip() and not block.strip().startswith("|")]
    return rows, remarks


def metric_notes(*headings: str) -> None:
    """A collapsed box with the definitions and limits behind the current page."""
    with st.expander(LABEL):
        for heading in headings:
            rows, remarks = catalog_section(heading)
            columns = [name for name in rows[0] if name not in TECHNICAL_COLUMNS]
            if len(headings) > 1:
                st.markdown(f"**{heading}**")
            st.markdown("\n".join([
                "| " + " | ".join(columns) + " |",
                "|" + "---|" * len(columns),
                *("| " + " | ".join(row[name] for name in columns) + " |" for row in rows),
            ]))
            for remark in remarks:
                st.markdown(remark)
        st.caption("All athlete data are synthetic.")
