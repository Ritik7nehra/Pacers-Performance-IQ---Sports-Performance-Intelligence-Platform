"""The weekly summary: what changed, who to follow up and how far to trust it.

    python -m src.reporting.weekly_report                      # the latest week in the data
    python -m src.reporting.weekly_report --as-of 2026-03-01 --output-dir outputs/weekly

With --output-dir it also writes the morning PDF and the Excel workbook for that date.
.github/workflows/weekly_report.yml runs it on a schedule.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from src.paths import PROCESSED_DIR, QUALITY_DIR, REPORTS_DIR
from src.reporting.kpis import ALERT_STATUSES, METRIC_LABELS, team_kpis

FILE_NAME = "WEEKLY_REPORT.md"
MOST_TEST_ROWS = 10


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
            *("| " + " | ".join(row) + " |" for row in rows), ""]


def _number(value: float, suffix: str = "") -> str:
    return "—" if pd.isna(value) else f"{value:.0f}{suffix}"


def _day(date: pd.Timestamp) -> str:
    return f"{date.day} {date:%b}"


def _last_week(frame: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    return frame[(frame["date"] > as_of - pd.Timedelta(days=7)) & (frame["date"] <= as_of)]


def build_text(daily: pd.DataFrame, tests: pd.DataFrame, schedule: pd.DataFrame, quality: pd.DataFrame,
               as_of: pd.Timestamp | None = None) -> str:
    as_of = pd.Timestamp(as_of) if as_of is not None else daily["date"].max()
    if not daily["date"].min() <= as_of <= daily["date"].max():
        raise ValueError(f"{as_of:%Y-%m-%d} is outside the data "
                         f"({daily['date'].min():%Y-%m-%d} to {daily['date'].max():%Y-%m-%d}).")
    week = _last_week(daily, as_of)
    before = _last_week(daily, as_of - pd.Timedelta(days=7))
    kpi = team_kpis(daily, as_of)
    surveys = [frame["survey_complete"].fillna(0).mean() * 100 for frame in (week, before)]
    flagged = week[week["readiness_status"].isin(ALERT_STATUSES)]

    lines = [
        f"# Weekly report: {_day(week['date'].min())} to {_day(as_of)} {as_of.year}",
        "",
        "Synthetic portfolio data. No real athlete or team. A flag starts a conversation; it is not a medical "
        "or participation decision.",
        "",
        "## The week in numbers",
        "",
        *_table(["", "This week", "Week before"], [
            ["Athlete-days flagged", _number(kpi["alert_rate_7d_pct"], "%"), _number(kpi["alert_rate_prior_7d_pct"], "%")],
            ["Mean readiness score", _number(kpi["mean_score_7d"]), _number(kpi["mean_score_prior_7d"])],
            ["Surveys completed", _number(surveys[0], "%"), _number(surveys[1], "%")],
        ]),
        "## Who to follow up",
        "",
    ]
    if flagged.empty:
        lines += ["No athlete was flagged this week.", ""]
    else:
        rows = []
        for athlete_id, days in flagged.groupby("athlete_id"):
            latest = week[week["athlete_id"] == athlete_id].sort_values("date").iloc[-1]
            discuss = int((days["readiness_status"] == "Discuss").sum())
            reason = days["top_contributing_factor"].mode().iloc[0]
            rows.append((-discuss, -len(days), athlete_id,
                         [latest["display_name"], str(len(days)), str(discuss), reason, latest["readiness_status"]]))
        lines += _table(["Athlete", "Days flagged", "Of which Discuss", "Most common reason", "Status at week end"],
                        [row for *_, row in sorted(rows)])

    moved = _last_week(tests, as_of)
    moved = moved[moved["change_signal"].isin(["Declined", "Improved"])]
    lines += ["## Test results that moved", ""]
    if moved.empty:
        lines += ["No test this week fell outside an athlete's usual range.", ""]
    else:
        names = daily[["athlete_id", "display_name"]].drop_duplicates()
        # Declines first, biggest moves first.
        moved = moved.merge(names, on="athlete_id", how="left")
        moved = moved.assign(size=-moved["performance_change_pct"].abs()).sort_values(
            ["change_signal", "size", "athlete_id", "test_name", "metric_name", "side"])
        lines += _table(["Athlete", "Test", "Metric", "Side", "Signal", "Change (+ is better)"], [
            [r.display_name, r.test_name, METRIC_LABELS.get(r.metric_name, r.metric_name), r.side, r.change_signal,
             f"{r.performance_change_pct:+.1f}%"]
            for r in moved.head(MOST_TEST_ROWS).itertuples()])
        if len(moved) > MOST_TEST_ROWS:
            lines += [f"{len(moved) - MOST_TEST_ROWS} more are in the dashboard's Testing lab.", ""]
        lines += ["About 1 result in 10 falls outside the range with nothing wrong, so check before acting.", ""]

    unscored = int((week["readiness_status"] == "Building baseline").sum())
    games = len(_last_week(schedule, as_of))
    lines += [
        "## How far to trust this",
        "",
        f"- {week['athlete_id'].nunique()} athletes and {games} game{'' if games == 1 else 's'} this week; "
        f"{unscored} athlete-days had too little history to score.",
        f"- The last data load rejected {quality['rows_rejected'].sum():,} source rows and corrected "
        f"{quality['values_corrected'].sum():,} values.",
        "- The season is simulated, so a report for the same date and data is always the same.",
        "- Definitions and limits: `docs/KPI_CATALOG.md`.",
        "",
    ]
    return "\n".join(lines)


def _inputs(processed_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    daily = pd.read_csv(processed_dir / "daily_status.csv", parse_dates=["date"])
    tests = pd.read_csv(processed_dir / "testing_change_analysis.csv", parse_dates=["date"])
    games = pd.read_csv(processed_dir / "game_readiness.csv", parse_dates=["date"])
    return daily, tests, games.drop_duplicates("game_id")


def build(processed_dir: Path = PROCESSED_DIR, quality_dir: Path = QUALITY_DIR, reports_dir: Path = REPORTS_DIR,
          output_path: Path | None = None, as_of: pd.Timestamp | None = None) -> Path:
    daily, tests, games = _inputs(processed_dir)
    quality = pd.read_csv(quality_dir / "cleaning_summary.csv")
    output_path = output_path or reports_dir / FILE_NAME
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(build_text(daily, tests, games, quality, as_of), encoding="utf-8")
    return output_path


def build_pack(output_dir: Path, processed_dir: Path = PROCESSED_DIR, quality_dir: Path = QUALITY_DIR,
               as_of: pd.Timestamp | None = None) -> list[Path]:
    """The weekly report with the PDF and workbook as they would have looked on that date."""
    from src.reporting import excel_report, pdf_report

    return [
        build(processed_dir, quality_dir, output_path=output_dir / FILE_NAME, as_of=as_of),
        pdf_report.build(processed_dir, output_path=output_dir / "morning_report.pdf", as_of=as_of),
        excel_report.build(processed_dir, output_path=output_dir / "performance_workbook.xlsx", as_of=as_of),
    ]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Write the weekly report.")
    parser.add_argument("--as-of", default="", help="Last day of the week, YYYY-MM-DD. Blank: latest day in the data.")
    parser.add_argument("--output-dir", type=Path, help="Also write the PDF and workbook here.")
    args = parser.parse_args(argv)
    try:
        as_of = pd.Timestamp(args.as_of) if args.as_of else None
        written = build_pack(args.output_dir, as_of=as_of) if args.output_dir else [build(as_of=as_of)]
    except ValueError as error:
        parser.error(str(error))
    for path in written:
        print(path)


if __name__ == "__main__":
    main()
