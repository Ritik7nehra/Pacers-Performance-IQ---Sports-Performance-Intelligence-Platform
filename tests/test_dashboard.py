"""Every dashboard page renders against a freshly built warehouse."""

from __future__ import annotations

import sys

import pytest
from streamlit.testing.v1 import AppTest

from src import paths

PAGES = ["morning", "athlete", "testing", "movement", "performance",
         "alert_quality", "statistics", "sql_workbench", "data_quality", "reports"]
APP = str(paths.ROOT / "dashboard" / "app.py")


@pytest.fixture(scope="module", autouse=True)
def temporary_warehouse(pipeline, dbt_build):
    """Point the app at the files built for this test run."""
    cached = ["data", "labels", "src.analytics.sql_guard"]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(paths, "DATABASE_PATH", pipeline["sqlite"])
        patch.setattr(paths, "DUCKDB_PATH", pipeline["duckdb"])
        patch.setattr(paths, "RAW_DIR", pipeline["raw"])
        for name in cached:
            patch.delitem(sys.modules, name, raising=False)
        yield
    for name in cached:
        sys.modules.pop(name, None)


def _open(page: str) -> AppTest:
    app = AppTest.from_file(APP, default_timeout=60)
    app.run()
    app.switch_page(f"views/{page}.py").run()
    return app


@pytest.mark.parametrize("page", PAGES)
def test_page_renders(page) -> None:
    app = _open(page)
    assert not app.exception, app.exception[0].message
    assert not app.error, [item.value for item in app.error]
    assert app.title


@pytest.mark.parametrize("page", ["morning", "athlete", "testing", "movement", "performance"])
def test_first_day_of_the_season_does_not_crash(page) -> None:
    app = _open(page)
    app.date_input[0].set_value(app.date_input[0].min).run()
    assert not app.exception, app.exception[0].message


def test_workbench_runs_a_query_and_refuses_a_write() -> None:
    app = _open("sql_workbench")
    app.button[0].click().run()
    assert len(app.dataframe[0].value) > 0
    app.text_area[0].set_value("DROP TABLE marts.dim_athlete").run()
    app.button[0].click().run()
    assert "Only SELECT" in app.error[0].value
