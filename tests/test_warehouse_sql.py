"""dbt models, their parity with pandas, and the SQL library."""

from __future__ import annotations

import duckdb
import pytest
import yaml

from src.analytics import sql_guard
from src.paths import DBT_DIR, SQL_DIR
from src.run_pipeline import dbt_variables

LIBRARY = sorted((SQL_DIR / "analysis").glob("*.sql"))


def test_dbt_defaults_match_settings(config) -> None:
    project = yaml.safe_load((DBT_DIR / "dbt_project.yml").read_text(encoding="utf-8"))
    assert project["vars"] == dbt_variables(config)


def test_dbt_build_and_data_tests_pass(dbt_build) -> None:
    """Includes the no-look-ahead test and the row-by-row match with pandas."""
    assert dbt_build["returncode"] == 0, dbt_build["output"]
    passed = {item["unique_id"].split(".")[2] for item in dbt_build["results"] if item["status"] == "pass"}
    assert {"assert_load_uses_only_prior_days", "assert_matches_python_pipeline"} <= passed


@pytest.mark.parametrize("path", LIBRARY, ids=lambda p: p.stem)
def test_library_query_answers_its_question(dbt_build, path) -> None:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("-- Question:")
    rows, _ = sql_guard.run_query(text, dbt_build["database"])
    assert not rows.empty


# --- The workbench accepts typed SQL, so it is treated as hostile input ---------
@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE marts.dim_athlete",
        "DELETE FROM marts.dim_athlete",
        "UPDATE marts.dim_athlete SET display_name = 'x'",
        "CREATE TABLE t AS SELECT 1",
        "SELECT 1; SELECT 2",
        "SELECT 1; DROP TABLE marts.dim_athlete",
        "ATTACH 'other.db' AS other",
        "COPY (SELECT 1) TO 'leak.csv'",
        "SET enable_external_access = true",
        "PRAGMA memory_limit='4GB'",
        "INSTALL httpfs",
        "",
        "SELEC 1",
    ],
)
def test_only_one_select_is_accepted(sql) -> None:
    with pytest.raises(sql_guard.QueryRejected):
        sql_guard.validate(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM read_csv('{secret}')",
        "SELECT * FROM read_text('{secret}')",
        "SELECT * FROM '{secret}'",
        "SELECT * FROM glob('{folder}/*')",
    ],
)
def test_queries_cannot_touch_files(dbt_build, tmp_path, sql) -> None:
    secret = tmp_path / "secret.csv"
    secret.write_text("password\nhunter2\n", encoding="utf-8")
    with pytest.raises(sql_guard.QueryRejected):
        sql_guard.run_query(sql.format(secret=secret, folder=tmp_path), dbt_build["database"])


def test_row_cap_and_timeout(dbt_build, monkeypatch) -> None:
    rows, truncated = sql_guard.run_query("SELECT * FROM range(10)", dbt_build["database"], max_rows=3)
    assert len(rows) == 3 and truncated
    monkeypatch.setattr(sql_guard, "TIMEOUT_SECONDS", 0.2)
    with pytest.raises(sql_guard.QueryRejected):
        sql_guard.run_query(
            "SELECT sum(a.range * b.range) FROM range(10000000) a, range(100000) b", dbt_build["database"]
        )


def test_workbench_connection_is_read_only(dbt_build) -> None:
    connection = duckdb.connect(str(dbt_build["database"]), read_only=True, config=sql_guard.CONNECTION_CONFIG)
    try:
        with pytest.raises(duckdb.Error):
            connection.execute("DELETE FROM marts.dim_athlete")
    finally:
        connection.close()
