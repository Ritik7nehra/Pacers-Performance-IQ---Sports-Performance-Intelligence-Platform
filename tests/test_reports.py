"""Every deliverable is generated and agrees with the marts."""

from __future__ import annotations

import pandas as pd
import pytest
from openpyxl import load_workbook

from src.paths import REPORTS_DIR
from src.reporting import excel_report, memo, pdf_report, powerbi_export
from src.reporting.kpis import team_kpis


def test_excel_formulas_agree_with_pandas(pipeline, tmp_path) -> None:
    formulas = pytest.importorskip("formulas")
    path = excel_report.build(pipeline["processed"], REPORTS_DIR, tmp_path / "book.xlsx")
    daily = pd.read_csv(pipeline["processed"] / "daily_status.csv", parse_dates=["date"])
    solution = formulas.ExcelModel().loads(str(path)).finish().calculate()
    values = {key.split("]")[1].upper(): value.value[0][0] for key, value in solution.items() if "]" in key}

    athlete = daily[daily["athlete_id"] == "P01"]
    assert values["ATHLETE SUMMARY'!E2"] == pytest.approx(athlete["readiness_score"].mean())
    assert values["ATHLETE SUMMARY'!F2"] == athlete["readiness_status"].isin(["Monitor", "Discuss"]).sum()
    kpi = team_kpis(daily)
    assert values["MORNING BOARD'!A4"] == kpi["discuss"]
    assert values["MORNING BOARD'!B4"] == kpi["monitor"]
    assert values["MORNING BOARD'!C4"] == pytest.approx(kpi["mean_score"])
    assert load_workbook(path).sheetnames[0] == "Read me"


def test_pdf_and_memo_are_written(pipeline, tmp_path) -> None:
    pdf = pdf_report.build(pipeline["processed"], output_path=tmp_path / "report.pdf")
    assert pdf.read_bytes().startswith(b"%PDF")
    text = memo.build(REPORTS_DIR, tmp_path / "summary.md").read_text(encoding="utf-8")
    assert "synthetic" in text and "## Limits" in text


def test_power_bi_tables_form_a_star(pipeline, tmp_path) -> None:
    folder = powerbi_export.export(pipeline["processed"], pipeline["clean"], REPORTS_DIR, tmp_path)
    tables = {path.stem: pd.read_csv(path) for path in folder.glob("*.csv")}
    assert set(tables) == set(powerbi_export.TABLES)
    assert tables["dim_athlete"]["athlete_id"].is_unique and tables["dim_date"]["date"].is_unique
    for name in ["fct_daily_readiness", "fct_test_change", "fct_player_game"]:
        assert set(tables[name]["athlete_id"]) <= set(tables["dim_athlete"]["athlete_id"])
        assert set(tables[name]["date"]) <= set(tables["dim_date"]["date"])
