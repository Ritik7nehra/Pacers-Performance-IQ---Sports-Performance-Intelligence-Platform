"""The workbook's lookups and pivot definitions, and the Power Query files."""

from __future__ import annotations

import re
import zipfile

import pandas as pd
import pytest
from openpyxl import load_workbook

from src.config import load_config
from src.paths import REPORTS_DIR, ROOT
from src.reporting import excel_report

QUERIES = ROOT / "excel" / "power_query"


@pytest.fixture(scope="module")
def workbook_path(pipeline, tmp_path_factory):
    return excel_report.build(pipeline["processed"], REPORTS_DIR, tmp_path_factory.mktemp("excel") / "book.xlsx")


@pytest.fixture(scope="module")
def daily(pipeline) -> pd.DataFrame:
    return pd.read_csv(pipeline["processed"] / "daily_status.csv", parse_dates=["date"])


def test_lookups_return_the_same_values_as_pandas(workbook_path, daily, pipeline) -> None:
    formulas = pytest.importorskip("formulas")
    model = formulas.ExcelModel().loads(str(workbook_path)).finish()
    tests = pd.read_csv(pipeline["processed"] / "testing_change_analysis.csv", parse_dates=["date"])

    def serial(day: pd.Timestamp) -> int:
        return (day - pd.Timestamp("1899-12-30")).days

    scored = daily.dropna(subset=["readiness_score"])
    athlete, day = scored.iloc[len(scored) // 2][["athlete_id", "date"]]
    sheet = f"'[{workbook_path.name}]ATHLETE LOOKUP'!"
    solution = model.calculate(inputs={f"{sheet}B3": athlete, f"{sheet}B4": serial(day)})
    shown = {key.split("!")[1]: value.value[0][0] for key, value in solution.items() if "ATHLETE LOOKUP" in key}

    season = daily[daily["athlete_id"] == athlete]
    row = season[season["date"] == day].iloc[0]
    jump = tests[(tests["athlete_id"] == athlete) & (tests["metric_name"] == "jump_height_cm")
                 & (tests["side"] == "Bilateral")].sort_values("date").iloc[-1]
    assert shown["B7"] == row["display_name"]
    assert shown["B8"] == row["position_group"]
    assert shown["B12"] == pytest.approx(row["readiness_score"])
    assert shown["B13"] == row["readiness_status"]
    assert shown["B17"] == pytest.approx(row["external_load_au"])
    assert shown["B20"] == serial(season["date"].max())
    assert shown["B21"] == season.sort_values("date")["readiness_status"].iloc[-1]
    assert shown["B25"] == pytest.approx(jump["session_mean"])
    assert shown["B27"] == jump["change_signal"]


def test_a_day_without_a_score_says_so(workbook_path, daily) -> None:
    formulas = pytest.importorskip("formulas")
    model = formulas.ExcelModel().loads(str(workbook_path)).finish()
    building = daily[daily["readiness_status"] == "Building baseline"].iloc[0]
    sheet = f"'[{workbook_path.name}]ATHLETE LOOKUP'!"
    solution = model.calculate(inputs={f"{sheet}B3": building["athlete_id"],
                                       f"{sheet}B4": (building["date"] - pd.Timestamp("1899-12-30")).days})
    assert solution[f"{sheet}B12"].value[0][0] == "Not scored"


def test_summary_and_board_formulas_match_pandas(workbook_path, daily) -> None:
    formulas = pytest.importorskip("formulas")
    solution = formulas.ExcelModel().loads(str(workbook_path)).finish().calculate()

    def cell(sheet: str, ref: str):
        return solution[f"'[{workbook_path.name}]{sheet}'!{ref}"].value[0][0]

    rows = load_workbook(workbook_path)["Athlete summary"].iter_rows(min_row=2, max_col=1, values_only=True)
    athletes = [athlete for (athlete,) in rows]
    assert sorted(athletes) == sorted(daily["athlete_id"].unique())
    for row, athlete in enumerate(athletes, start=2):
        season = daily[daily["athlete_id"] == athlete]
        scored = (season["readiness_status"] != "Building baseline").sum()
        flagged = season["readiness_status"].isin(["Monitor", "Discuss"]).sum()
        expected = [scored, season["readiness_score"].mean(), flagged, flagged / scored,
                    season["sleep_hours"].mean(), season["fatigue_1_10"].mean(), season["survey_complete"].mean()]
        shown = [cell("ATHLETE SUMMARY", f"{column}{row}") for column in "DEFGHIJ"]
        assert shown == pytest.approx(expected), athlete

    today = daily[daily["date"] == daily["date"].max()]
    assert cell("MORNING BOARD", "A4") == (today["readiness_status"] == "Discuss").sum()
    assert cell("MORNING BOARD", "B4") == (today["readiness_status"] == "Monitor").sum()
    assert cell("MORNING BOARD", "C4") == pytest.approx(today["readiness_score"].mean())
    assert cell("MORNING BOARD", "D4") == len(today)


def test_pivot_tables_read_the_daily_table(workbook_path, daily) -> None:
    book = load_workbook(workbook_path)
    headings = [cell.value for cell in book["Daily data"][1]]
    assert book["Daily data"].tables["DailyStatus"].ref.endswith(str(len(daily) + 1))
    for sheet, (_, expected) in excel_report.PIVOTS.items():
        pivot = book[sheet]._pivots[0]
        cache = pivot.cache
        assert cache.cacheSource.worksheetSource.name == "DailyStatus"
        assert cache.refreshOnLoad
        assert [field.name for field in cache.cacheFields] == headings
        assert headings[pivot.rowFields[0].x] == expected.rows
        assert headings[pivot.colFields[0].x] == expected.columns
        assert headings[pivot.dataFields[0].fld] == expected.value
        # The item list of an axis must hold every value in that column.
        items = {item.v for item in cache.cacheFields[pivot.colFields[0].x].sharedItems._fields}
        column = headings.index(expected.columns) + 1
        assert items == {book["Daily data"].cell(row=row, column=column).value for row in range(2, len(daily) + 2)}
    with zipfile.ZipFile(workbook_path) as archive:
        assert sum(name.startswith("xl/pivotCache/pivotCacheDefinition") for name in archive.namelist()) == 1


def test_building_twice_gives_the_same_bytes(pipeline, tmp_path) -> None:
    first = excel_report.build(pipeline["processed"], REPORTS_DIR, tmp_path / "one.xlsx")
    second = excel_report.build(pipeline["processed"], REPORTS_DIR, tmp_path / "two.xlsx")
    assert first.read_bytes() == second.read_bytes()


# --- Power Query: not run here, so check what each file refers to -------------------
def _query(name: str) -> str:
    return (QUERIES / f"{name}.pq").read_text(encoding="utf-8")


def test_power_query_reads_files_and_columns_that_exist(pipeline) -> None:
    for name in ["Wellness_Clean", "Wellness_Check"]:
        for relative in re.findall(r'"((?:raw|clean)/\w+\.csv)"', _query(name)):
            assert (pipeline["base"] / relative).exists(), relative
    raw = list(pd.read_csv(pipeline["raw"] / "wellness.csv", nrows=0).columns)
    used = set(re.findall(r"r\[(\w+)\]", _query("Wellness_Clean"))) - {"p", "line"}
    assert used == set(raw)


def test_power_query_output_matches_the_pipeline_columns(pipeline) -> None:
    columns = list(pd.read_csv(pipeline["clean"] / "wellness.csv", nrows=0).columns)
    listed = re.search(r"Columns = \{(.*?)\},\n\n", _query("Wellness_Clean"), re.S).group(1)
    assert re.findall(r'"(\w+)"', listed) == columns
    assert set(re.findall(r'\{"(\w+)", (?:type \w+|Int64\.Type)\}', _query("Wellness_Check"))) == set(columns)


def test_power_query_uses_the_season_in_settings() -> None:
    data = load_config()["data"]
    for name, key in [("SeasonStart", "start_date"), ("SeasonEnd", "end_date")]:
        year, month, day = map(int, re.search(rf"{name} = #date\((\d+), (\d+), (\d+)\)", _query("Wellness_Clean")).groups())
        assert f"{year:04d}-{month:02d}-{day:02d}" == str(data[key])


def test_weekly_grouping_names_real_table_columns() -> None:
    headings = {label for _, label in excel_report.DAILY_COLUMNS}
    source = _query("Athlete_Week")
    typed = re.search(r"Table\.TransformColumnTypes\(Daily, \{(.*?)\}\),\n    Weeks", source, re.S).group(1)
    assert set(re.findall(r'\{"([^"]+)", type', typed)) <= headings
