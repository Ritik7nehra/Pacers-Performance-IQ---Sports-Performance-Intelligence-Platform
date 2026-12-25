"""The weekly report agrees with the data and the schedule file is safe to run."""

from __future__ import annotations

import pandas as pd
import pytest
import yaml
from openpyxl import load_workbook

from src.paths import REPORTS_DIR, ROOT
from src.reporting import weekly_report

WORKFLOW = ROOT / ".github" / "workflows" / "weekly_report.yml"


def _section(text: str, heading: str) -> list[list[str]]:
    body = text.split(f"## {heading}\n")[1].split("\n## ")[0]
    rows = [line.strip("|").split("|") for line in body.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in row] for row in rows if not row[0].startswith("-")][1:]


def test_weekly_numbers_match_the_daily_table(pipeline, tmp_path) -> None:
    daily = pd.read_csv(pipeline["processed"] / "daily_status.csv", parse_dates=["date"])
    as_of = daily["date"].max() - pd.Timedelta(days=30)
    path = weekly_report.build(pipeline["processed"], pipeline["quality"], output_path=tmp_path / "w.md", as_of=as_of)
    text = path.read_text(encoding="utf-8")

    week = daily[(daily["date"] > as_of - pd.Timedelta(days=7)) & (daily["date"] <= as_of)]
    scored = week[week["readiness_status"] != "Building baseline"]
    flagged = week[week["readiness_status"].isin(["Monitor", "Discuss"])]
    numbers = {row[0]: row[1] for row in _section(text, "The week in numbers")}
    assert numbers["Athlete-days flagged"] == f"{len(flagged) / len(scored) * 100:.0f}%"
    assert numbers["Mean readiness score"] == f"{week['readiness_score'].mean():.0f}"

    followed = {row[0]: int(row[1]) for row in _section(text, "Who to follow up")}
    assert followed == flagged.groupby("display_name").size().to_dict()


def test_first_week_has_nothing_to_compare_with(pipeline, tmp_path) -> None:
    daily = pd.read_csv(pipeline["processed"] / "daily_status.csv", parse_dates=["date"])
    path = weekly_report.build(pipeline["processed"], pipeline["quality"], output_path=tmp_path / "w.md",
                               as_of=daily["date"].min() + pd.Timedelta(days=2))
    text = path.read_text(encoding="utf-8")
    assert "| Athlete-days flagged | — | — |" in text
    assert "No athlete was flagged this week." in text


def test_a_date_outside_the_data_is_refused(pipeline, tmp_path) -> None:
    with pytest.raises(ValueError, match="outside the data"):
        weekly_report.build(pipeline["processed"], pipeline["quality"], output_path=tmp_path / "w.md",
                            as_of=pd.Timestamp("2031-01-01"))


def test_pack_stops_at_the_report_date(pipeline, tmp_path) -> None:
    daily = pd.read_csv(pipeline["processed"] / "daily_status.csv", parse_dates=["date"])
    as_of = daily["date"].max() - pd.Timedelta(days=45)
    report, pdf, workbook = weekly_report.build_pack(tmp_path, pipeline["processed"], pipeline["quality"], as_of)
    assert report.exists() and pdf.read_bytes().startswith(b"%PDF")
    dates = [row[0] for row in load_workbook(workbook, read_only=True)["Daily data"].iter_rows(min_row=2, values_only=True)]
    assert max(dates) == as_of.to_pydatetime()


def test_committed_weekly_report_is_current(pipeline, tmp_path) -> None:
    fresh = weekly_report.build(pipeline["processed"], pipeline["quality"], output_path=tmp_path / "w.md")
    committed = (REPORTS_DIR / weekly_report.FILE_NAME).read_text(encoding="utf-8")
    assert fresh.read_text(encoding="utf-8") == committed, "Run `python -m src.run_pipeline` and commit."


def test_schedule_runs_weekly_and_keeps_user_input_out_of_the_shell() -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    triggers = workflow[True]  # YAML reads the key "on" as a boolean
    assert len(triggers["schedule"][0]["cron"].split()) == 5 and "workflow_dispatch" in triggers
    assert workflow["permissions"] == {"contents": "read"}
    scripts = [step["run"] for step in workflow["jobs"]["report"]["steps"] if "run" in step]
    assert all("${{" not in script for script in scripts)
