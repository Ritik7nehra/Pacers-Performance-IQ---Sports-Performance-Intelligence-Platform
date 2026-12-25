"""Structural checks for the Power BI project. They do not replace opening it in
Power BI Desktop, which needs Windows."""

from __future__ import annotations

import json
import re

from src.paths import REPORTS_DIR
from src.reporting import powerbi_model
from src.reporting.powerbi_export import TABLES


def test_committed_project_matches_the_generator() -> None:
    for relative, content in powerbi_model.files().items():
        path = powerbi_model.POWERBI_DIR / relative
        assert path.read_text(encoding="utf-8") == content, f"{relative}: run python -m src.reporting.powerbi_model"


def test_model_columns_match_the_exported_files() -> None:
    for table, columns in TABLES.items():
        header = (REPORTS_DIR / "powerbi" / f"{table}.csv").read_text(encoding="utf-8").splitlines()[0]
        assert header.split(",") == columns
        assert re.findall(r"^\tcolumn (\S+)$", powerbi_model.table_tmdl(table), flags=re.MULTILINE) == columns


def test_dax_only_references_things_that_exist() -> None:
    measures = {name for group in powerbi_model.MEASURES.values() for name, *_ in group}
    for group in powerbi_model.MEASURES.values():
        for name, dax, *_ in group:
            for table, column in re.findall(r"(\w+)\[([^\]]+)\]", dax):
                assert column in TABLES[table], f"{name}: {table}[{column}]"
            for reference in re.findall(r"(?<![\w\]])\[([^\]]+)\]", dax):
                assert reference in measures, f"{name}: [{reference}]"


def test_relationships_and_json_are_valid() -> None:
    for fact, fact_column, dimension, dimension_column in powerbi_model.RELATIONSHIPS:
        assert fact_column in TABLES[fact] and dimension_column in TABLES[dimension]
    for relative, content in powerbi_model.files().items():
        if not relative.endswith(".tmdl"):
            json.loads(content)
