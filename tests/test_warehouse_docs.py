"""The data model, KPI list and speed-up example are checked against the built warehouses."""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing

import duckdb
import pytest

from src.analytics import query_benchmark
from src.paths import ROOT, SQL_DIR
from src.reporting import data_model

KPI_DOCUMENT = ROOT / "docs" / "KPI_CATALOG.md"
# `marts.table.column` (DuckDB) or `table.column` (SQLite), as written in the KPI list.
COLUMN_REFERENCE = re.compile(r"`(marts\.)?((?:dim|fct|fact|mart|audit|meta)_\w+)\.(\w+)`")


def test_committed_data_model_document_is_current(pipeline) -> None:
    committed = (ROOT / "docs" / "DATA_MODEL.md").read_text(encoding="utf-8")
    assert data_model.render(pipeline["sqlite"]) == committed, "Run `python -m src.run_pipeline` and commit."


@pytest.mark.parametrize("table", list(data_model.MART_GRAINS))
def test_stated_key_of_each_calculated_table_is_unique(pipeline, table) -> None:
    keys = ", ".join(data_model.MART_GRAINS[table][1])
    with closing(sqlite3.connect(pipeline["sqlite"])) as connection:
        total, distinct = connection.execute(
            f"SELECT (SELECT COUNT(*) FROM {table}), (SELECT COUNT(*) FROM (SELECT DISTINCT {keys} FROM {table}))"
        ).fetchone()
    assert total == distinct > 0


def test_every_sqlite_table_has_a_grain(pipeline) -> None:
    with closing(sqlite3.connect(pipeline["sqlite"])) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert tables == set(data_model.SOURCE_GRAINS) | set(data_model.MART_GRAINS)


def test_every_dbt_mart_has_a_grain_and_a_key(dbt_build) -> None:
    documented = {mart["name"]: mart for mart in data_model.dbt_marts()}
    with closing(duckdb.connect(str(dbt_build["database"]), read_only=True)) as connection:
        built = {row[0] for row in connection.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'marts'").fetchall()}
    assert set(documented) == built
    assert all(mart["key"] and mart["grain"] for mart in documented.values())


def test_kpi_list_names_only_columns_that_exist(pipeline, dbt_build) -> None:
    references = COLUMN_REFERENCE.findall(KPI_DOCUMENT.read_text(encoding="utf-8"))
    assert len(references) > 20
    with closing(duckdb.connect(str(dbt_build["database"]), read_only=True)) as warehouse, \
            closing(sqlite3.connect(pipeline["sqlite"])) as lite:
        for schema, table, column in references:
            if schema:
                columns = {row[0] for row in warehouse.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = 'marts' AND table_name = ?", [table]).fetchall()}
            else:
                columns = {row[1] for row in lite.execute(f"PRAGMA table_info({table})")}
            assert column in columns, f"{schema}{table}.{column}"


def test_kpi_list_points_to_queries_and_files_that_exist() -> None:
    text = KPI_DOCUMENT.read_text(encoding="utf-8")
    numbers = {path.name[:2] for path in (SQL_DIR / "analysis").glob("*.sql")}
    for cell in re.findall(r"\| (\d\d(?:, \d\d)*) \|", text):
        assert set(cell.split(", ")) <= numbers, cell
    for target in re.findall(r"\]\((\.\./[^)]+)\)", text):
        assert (KPI_DOCUMENT.parent / target).exists(), target


# --- The speed-up example: the fast versions must give the same answer -------------
def test_speed_up_variants_return_the_same_rows_and_use_the_index(pipeline) -> None:
    results = query_benchmark.measure(pipeline["sqlite"], copies=(1,), repeats=1)  # raises if rows differ
    plans = {item["variant"]: " ".join(item["plan"]) for item in results}
    assert "SCAN p" in plans["Correlated subquery, no index"]
    assert "SEARCH p USING COVERING INDEX" in plans["Same query, with an index"]
    assert all(item["rows"] > 0 for item in results)


def test_a_different_answer_is_noticed() -> None:
    rows = [("P01", "2025-10-01", None), ("P01", "2025-10-02", 10.0)]
    assert query_benchmark.same_results(rows, [rows[0], ("P01", "2025-10-02", 10.0 + 1e-9)])
    assert not query_benchmark.same_results(rows, [rows[0], ("P01", "2025-10-02", 11.0)])
    assert not query_benchmark.same_results(rows, rows[:1])


def test_the_window_query_leaves_out_today() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE session_load (athlete_id TEXT, date TEXT, external_load_au REAL)")
        connection.executemany("INSERT INTO session_load VALUES ('P01', ?, ?)",
                               [("2025-10-01", 1), ("2025-10-02", 2), ("2025-10-29", 4), ("2025-10-31", 8)])
        for name in ["01_correlated_subquery.sql", "02_window_function.sql"]:
            rows = connection.execute((SQL_DIR / "optimization" / name).read_text()).fetchall()
            # 29 Oct still sees 1 and 2 Oct (28 and 27 days back); 31 Oct sees only 29 Oct.
            assert [row[2] for row in rows] == [None, 1, 3, 4], name
