"""Run a user-typed query against DuckDB without letting it touch anything else.

Three independent limits, because a web text box is untrusted input:
1. exactly one SELECT statement is accepted;
2. the connection is read-only with external access disabled, so it cannot read
   or write files, load extensions or attach other databases;
3. rows, run time and DuckDB's working memory are capped. A single very large value is built outside that
   memory cap, so this limits mistakes rather than a determined visitor.
"""

from __future__ import annotations

import threading
from pathlib import Path

import duckdb
import pandas as pd

from src.paths import DUCKDB_PATH

MAX_ROWS = 2000
TIMEOUT_SECONDS = 10.0
CONNECTION_CONFIG = {"enable_external_access": "false", "memory_limit": "512MB", "threads": "2"}


class QueryRejected(ValueError):
    """The text is not something the workbench will run."""


def validate(sql: str) -> str:
    try:
        statements = duckdb.extract_statements(sql)
    except duckdb.Error as error:
        raise QueryRejected(f"Could not parse the query: {error}") from error
    if len(statements) != 1:
        raise QueryRejected("Enter exactly one statement.")
    if statements[0].type != duckdb.StatementType.SELECT:
        raise QueryRejected("Only SELECT queries are allowed.")
    return statements[0].query


def run_query(sql: str, database: Path = DUCKDB_PATH, max_rows: int = MAX_ROWS) -> tuple[pd.DataFrame, bool]:
    """Return ``(rows, truncated)``."""
    query = validate(sql)
    connection = duckdb.connect(str(database), read_only=True, config=CONNECTION_CONFIG)
    timer = threading.Timer(TIMEOUT_SECONDS, connection.interrupt)
    try:
        timer.start()
        cursor = connection.execute(query)
        columns = [item[0] for item in cursor.description]
        rows = cursor.fetchmany(max_rows + 1)
    except duckdb.InterruptException as error:
        raise QueryRejected(f"Stopped after {TIMEOUT_SECONDS:.0f} seconds.") from error
    except duckdb.Error as error:
        raise QueryRejected(str(error)) from error
    finally:
        timer.cancel()
        connection.close()
    return pd.DataFrame(rows[:max_rows], columns=columns), len(rows) > max_rows
