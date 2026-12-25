"""Staff workbook with live formulas, so the numbers can be traced and re-cut."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule, DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from src.paths import PROCESSED_DIR, REPORTS_DIR
from src.reporting import theme
from src.reporting.kpis import team_kpis

HEADER_FILL = PatternFill("solid", fgColor=theme.HEADER.lstrip("#"))
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=16, color=theme.HEADER.lstrip("#"))
THIN = Side(style="thin", color="D9DDE3")
STATUS_FILLS = {"Discuss": "F4B8B8", "Monitor": "FDE5A8", "Normal": "CBEBCF"}

DAILY_COLUMNS = [
    ("date", "Date"),
    ("athlete_id", "Athlete ID"),
    ("position_group", "Position"),
    ("readiness_score", "Score"),
    ("readiness_status", "Status"),
    ("top_contributing_factor", "Primary reason"),
    ("data_confidence", "Confidence"),
    ("sleep_hours", "Sleep h"),
    ("fatigue_1_10", "Fatigue"),
    ("soreness_1_10", "Soreness"),
    ("external_load_au", "External load AU"),
    ("jump_height_cm", "Jump cm"),
    ("survey_complete", "Survey done"),
]


def _header(sheet, row: int, labels: list[str]) -> None:
    for column, label in enumerate(labels, start=1):
        cell = sheet.cell(row=row, column=column, value=label)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(vertical="center", wrap_text=True)


def _widths(sheet, widths: list[float]) -> None:
    for column, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width


def _value(value):
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime().date()
    return value.item() if hasattr(value, "item") else value


def _status_formatting(sheet, cells: str) -> None:
    for status, color in STATUS_FILLS.items():
        sheet.conditional_formatting.add(
            cells, CellIsRule(operator="equal", formula=[f'"{status}"'], fill=PatternFill("solid", bgColor=color))
        )


def build_workbook(
    daily: pd.DataFrame,
    tests: pd.DataFrame,
    methods: pd.DataFrame | None = None,
) -> Workbook:
    book = Workbook()
    as_of = team_kpis(daily)["as_of"]

    # --- Read me -------------------------------------------------------------
    readme = book.active
    readme.title = "Read me"
    readme["A1"] = "Pacers Performance IQ: staff workbook"
    readme["A1"].font = TITLE_FONT
    lines = [
        "Unofficial portfolio project. All athlete data are synthetic.",
        f"Data as of {as_of:%d %b %Y}.",
        "",
        "Morning board: who to talk to today, and why.",
        "Athlete summary: season view per athlete, calculated live from Daily data.",
        "Test signals: latest result per athlete and test, against their own baseline.",
        "Alert quality: how well each scoring design finds disrupted days.",
        "Daily data: one row per athlete per day (an Excel table, ready for a PivotTable).",
        "",
        "Scores support a conversation. They are not medical advice or clearance.",
    ]
    for index, line in enumerate(lines, start=3):
        readme.cell(row=index, column=1, value=line)
    readme.column_dimensions["A"].width = 96

    # --- Daily data ------------------------------------------------------------
    data = book.create_sheet("Daily data")
    _header(data, 1, [label for _, label in DAILY_COLUMNS])
    ordered = daily.sort_values(["athlete_id", "date"])
    for record in ordered[[c for c, _ in DAILY_COLUMNS]].itertuples(index=False):
        data.append([_value(v) for v in record])
    last = len(ordered) + 1
    for row in range(2, last + 1):
        data.cell(row=row, column=1).number_format = "yyyy-mm-dd"
        data.cell(row=row, column=4).number_format = "0.0"
    table = Table(displayName="DailyStatus", ref=f"A1:{get_column_letter(len(DAILY_COLUMNS))}{last}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
    data.add_table(table)
    data.freeze_panes = "C2"
    _widths(data, [12, 11, 10, 8, 18, 36, 11, 9, 9, 10, 15, 9, 11])

    def span(column: str) -> str:
        letter = get_column_letter([c for c, _ in DAILY_COLUMNS].index(column) + 1)
        return f"'Daily data'!${letter}$2:${letter}${last}"

    # --- Morning board ----------------------------------------------------------
    board = book.create_sheet("Morning board", 1)
    board["A1"] = f"Morning board: {as_of:%A %d %B %Y}"
    board["A1"].font = TITLE_FONT
    today = daily[daily["date"] == as_of].sort_values("readiness_score")
    first, final = 8, 7 + len(today)
    for column, (label, formula, number_format) in enumerate(
        [
            ("Discuss", f'=COUNTIF($D${first}:$D${final},"Discuss")', "0"),
            ("Monitor", f'=COUNTIF($D${first}:$D${final},"Monitor")', "0"),
            ("Team mean score", f"=AVERAGE($C${first}:$C${final})", "0.0"),
            ("Athletes", f"=COUNTA($A${first}:$A${final})", "0"),
        ],
        start=1,
    ):
        board.cell(row=3, column=column, value=label).font = Font(color="667085", size=9)
        cell = board.cell(row=4, column=column, value=formula)
        cell.font, cell.number_format = Font(bold=True, size=20, color=theme.HEADER.lstrip("#")), number_format
        cell.border = Border(top=Side(style="medium", color=theme.ACCENT.lstrip("#")))
    _header(board, 7, ["Athlete", "Position", "Score", "Status", "Primary reason", "Confidence", "Suggested next step"])
    for offset, row in enumerate(today.itertuples(), start=0):
        values = [row.display_name, row.position_group, _value(row.readiness_score), row.readiness_status,
                  row.top_contributing_factor, row.data_confidence, row.action_note]
        for column, value in enumerate(values, start=1):
            cell = board.cell(row=first + offset, column=column, value=value)
            cell.border = Border(bottom=THIN)
        board.cell(row=first + offset, column=3).number_format = "0.0"
    _status_formatting(board, f"D{first}:D{final}")
    board.conditional_formatting.add(
        f"C{first}:C{final}",
        DataBarRule(start_type="num", start_value=0, end_type="num", end_value=100, color=theme.BLUE.lstrip("#")),
    )
    board.freeze_panes = board[f"A{first}"]
    _widths(board, [15, 11, 17, 18, 36, 12, 78])

    # --- Athlete summary (live formulas) -----------------------------------------
    summary = book.create_sheet("Athlete summary", 2)
    _header(summary, 1, ["Athlete ID", "Athlete", "Position", "Scored days", "Mean score", "Alert days",
                         "Alert rate", "Mean sleep h", "Mean fatigue", "Survey compliance"])
    roster = daily[["athlete_id", "display_name", "position_group"]].drop_duplicates().sort_values("athlete_id")
    for offset, athlete in enumerate(roster.itertuples(index=False), start=2):
        key = f"$A{offset}"
        summary.append(
            [
                athlete.athlete_id,
                athlete.display_name,
                athlete.position_group,
                f'=COUNTIFS({span("athlete_id")},{key},{span("readiness_status")},"<>Building baseline")',
                f'=AVERAGEIFS({span("readiness_score")},{span("athlete_id")},{key})',
                f'=COUNTIFS({span("athlete_id")},{key},{span("readiness_status")},"Monitor")'
                f'+COUNTIFS({span("athlete_id")},{key},{span("readiness_status")},"Discuss")',
                f"=IF(D{offset}=0,0,F{offset}/D{offset})",
                f'=AVERAGEIFS({span("sleep_hours")},{span("athlete_id")},{key})',
                f'=AVERAGEIFS({span("fatigue_1_10")},{span("athlete_id")},{key})',
                f'=AVERAGEIFS({span("survey_complete")},{span("athlete_id")},{key})',
            ]
        )
        for column, number_format in [(5, "0.0"), (7, "0.0%"), (8, "0.00"), (9, "0.00"), (10, "0.0%")]:
            summary.cell(row=offset, column=column).number_format = number_format
    summary.freeze_panes = "D2"
    _widths(summary, [11, 14, 10, 12, 11, 11, 11, 13, 13, 18])

    # --- Test signals -------------------------------------------------------------
    signals = book.create_sheet("Test signals", 3)
    latest = (
        tests.sort_values("date").groupby(["athlete_id", "test_name", "metric_name", "side"], as_index=False).tail(1)
        .sort_values(["athlete_id", "test_name", "metric_name", "side"])
    )
    columns = [("athlete_id", "Athlete ID", None), ("date", "Date", "yyyy-mm-dd"), ("test_name", "Test", None),
               ("metric_name", "Metric", None), ("side", "Side", None), ("session_mean", "Result", "0.000"),
               ("baseline_mean", "Own baseline", "0.000"), ("signal_threshold", "Change needed", "0.000"),
               ("performance_change_pct", "Change % (+ is better)", "+0.0;-0.0;0.0"), ("change_signal", "Signal", None)]
    _header(signals, 1, [label for _, label, _ in columns])
    for record in latest[[c for c, _, _ in columns]].itertuples(index=False):
        signals.append([_value(v) for v in record])
    for column, (_, _, number_format) in enumerate(columns, start=1):
        if number_format:
            for row in range(2, len(latest) + 2):
                signals.cell(row=row, column=column).number_format = number_format
    for text, color in [("Declined", "F4B8B8"), ("Improved", "CBEBCF")]:
        signals.conditional_formatting.add(
            f"J2:J{len(latest) + 1}",
            CellIsRule(operator="equal", formula=[f'"{text}"'], fill=PatternFill("solid", bgColor=color)),
        )
    signals.auto_filter.ref = f"A1:J{len(latest) + 1}"
    signals.freeze_panes = "B2"
    _widths(signals, [11, 12, 11, 30, 10, 10, 13, 14, 22, 18])

    # --- Alert quality -----------------------------------------------------------
    if methods is not None:
        quality = book.create_sheet("Alert quality", 4)
        _header(quality, 1, ["Method", "Average precision", "Recall at 10% alerts", "Precision at 10% alerts"])
        ordered_methods = methods.sort_values("average_precision")
        for row in ordered_methods.itertuples():
            quality.append([row.label, row.average_precision, row.recall, row.precision])
        for row in range(2, len(ordered_methods) + 2):
            quality.cell(row=row, column=2).number_format = "0.000"
            quality.cell(row=row, column=3).number_format = "0%"
            quality.cell(row=row, column=4).number_format = "0%"
        chart = BarChart()
        chart.type, chart.style, chart.title = "bar", 10, "Average precision on held-out seasons"
        chart.add_data(Reference(quality, min_col=2, min_row=1, max_row=len(ordered_methods) + 1), titles_from_data=True)
        chart.set_categories(Reference(quality, min_col=1, min_row=2, max_row=len(ordered_methods) + 1))
        chart.legend = None
        chart.width, chart.height = 24, 11
        chart.x_axis.delete = False
        chart.y_axis.delete = False
        quality.add_chart(chart, f"A{len(ordered_methods) + 4}")
        _widths(quality, [52, 18, 20, 22])

    for sheet in book.worksheets:
        sheet.sheet_view.showGridLines = sheet.title == "Daily data"
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = 1, 0
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
    stamp = dt.datetime.combine(as_of.date(), dt.time(6, 0))
    book.properties.created = book.properties.modified = stamp
    book.properties.creator = "Pacers Performance IQ pipeline"
    return book


def build(
    processed_dir: Path = PROCESSED_DIR,
    reports_dir: Path = REPORTS_DIR,
    output_path: Path | None = None,
) -> Path:
    daily = pd.read_csv(processed_dir / "daily_status.csv", parse_dates=["date"])
    tests = pd.read_csv(processed_dir / "testing_change_analysis.csv", parse_dates=["date"])
    comparison = reports_dir / "alert_quality" / "method_comparison.csv"
    methods = pd.read_csv(comparison) if comparison.exists() else None
    output_path = output_path or reports_dir / "performance_workbook.xlsx"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    build_workbook(daily, tests, methods).save(output_path)
    return output_path


if __name__ == "__main__":
    print(build())
