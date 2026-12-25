"""Staff workbook with live formulas, so the numbers can be traced and re-cut."""

from __future__ import annotations

import datetime as dt
import io
import re
import zipfile
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule, DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

from src.paths import PROCESSED_DIR, REPORTS_DIR
from src.reporting import excel_pivots, theme
from src.reporting.kpis import action_queue, team_kpis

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
    ("month", "Month"),  # for the pivot tables
    ("lookup_key", "Lookup key"),  # athlete and date as one value, for the lookups
]

# Pivot sheet -> what it shows.
PIVOTS = {
    "Pivot - status": ("Athlete-days by status", excel_pivots.Pivot(
        "StatusByAthlete", "Athlete ID", "Status", "Date", "count", "Athlete-days")),
    "Pivot - load": ("Average external load (AU) by position and month", excel_pivots.Pivot(
        "LoadByMonth", "Position", "Month", "External load AU", "average", "Average load")),
}
EXCEL_DAY_ZERO = dt.datetime(1899, 12, 30)
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")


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


def _lookup_key(athlete_id: str, date: pd.Timestamp) -> str:
    """Matches the Excel expression athlete & "|" & date, where a date is its serial number."""
    return f"{athlete_id}|{(date - EXCEL_DAY_ZERO).days}"


def _athlete_lookup(book: Workbook, index: int, span, roster_size: int, signal_rows: int,
                    default_athlete: str, first_date: pd.Timestamp, as_of: pd.Timestamp) -> None:
    """Pick an athlete and a date; XLOOKUP and INDEX/MATCH fetch the rest."""
    sheet = book.create_sheet("Athlete lookup", index)
    sheet["A1"] = "Athlete lookup"
    sheet["A1"].font = TITLE_FONT
    sheet["A2"] = "Change the two shaded cells. Everything else is looked up."

    def summary(column: str) -> str:
        return f"'Athlete summary'!${column}$2:${column}${roster_size + 1}"

    def signal(column: str) -> str:
        return f"'Test signals'!${column}$2:${column}${signal_rows + 1}"

    for row, label, value, number_format in [(3, "Athlete ID", default_athlete, "@"),
                                             (4, "Date", as_of.date(), "yyyy-mm-dd")]:
        sheet.cell(row=row, column=1, value=label).font = Font(bold=True)
        cell = sheet.cell(row=row, column=2, value=value)
        cell.fill, cell.number_format = INPUT_FILL, number_format
    athletes = DataValidation(type="list", formula1=summary("A"), allow_blank=False, showErrorMessage=True,
                              error="Pick an athlete from the list.")
    days = DataValidation(type="date", operator="between", formula1=str((first_date - EXCEL_DAY_ZERO).days),
                          formula2=str((as_of - EXCEL_DAY_ZERO).days), showErrorMessage=True,
                          error=f"Pick a date from {first_date:%Y-%m-%d} to {as_of:%Y-%m-%d}.")
    for validation, cell in [(athletes, "B3"), (days, "B4")]:
        sheet.add_data_validation(validation)
        validation.add(cell)

    row_of_athlete = f"MATCH($B$3,{summary('A')},0)"
    row_of_day = f'MATCH($B$3&"|"&$B$4,{span("lookup_key")},0)'

    def on_the_day(column: str, blank: str = "Not recorded") -> str:
        found = f"INDEX({span(column)},{row_of_day})"
        return f'=IFERROR(IF({found}="","{blank}",{found}),"No record")'

    def most_recent(column: str) -> str:
        # Search from the bottom: the daily table is sorted by athlete, then date.
        return f'=_xlfn.XLOOKUP($B$3,{span("athlete_id")},{span(column)},"No record",0,-1)'

    def latest_jump(column: str) -> str:
        return (f'=IFERROR(INDEX({signal(column)},MATCH($B$3&"|CMJ|jump_height_cm|Bilateral",'
                f'{signal("K")},0)),"No test")')

    sections = [
        ("Profile", [
            ("Name", f'=_xlfn.XLOOKUP($B$3,{summary("A")},{summary("B")},"Not found")', None),
            ("Position", f"=INDEX({summary('C')},{row_of_athlete})", None),
            ("Season alert rate", f"=INDEX({summary('G')},{row_of_athlete})", "0.0%"),
        ]),
        ("On the chosen date", [
            ("Readiness score", on_the_day("readiness_score", "Not scored"), "0.0"),
            ("Status", on_the_day("readiness_status"), None),
            ("Primary reason", on_the_day("top_contributing_factor"), None),
            ("Confidence", on_the_day("data_confidence"), None),
            ("Sleep hours", on_the_day("sleep_hours"), "0.00"),
            ("External load AU", on_the_day("external_load_au"), "0"),
        ]),
        ("Most recent record", [
            ("Date", most_recent("date"), "yyyy-mm-dd"),
            ("Status", most_recent("readiness_status"), None),
        ]),
        ("Latest jump test", [
            ("Test date", latest_jump("B"), "yyyy-mm-dd"),
            ("Jump height (cm)", latest_jump("F"), "0.0"),
            ("Own baseline (cm)", latest_jump("G"), "0.0"),
            ("Signal", latest_jump("J"), None),
        ]),
    ]
    row = 6
    for heading, lines in sections:
        _header(sheet, row, [heading, ""])
        for label, formula, number_format in lines:
            row += 1
            sheet.cell(row=row, column=1, value=label)
            cell = sheet.cell(row=row, column=2, value=formula)
            cell.border, cell.alignment = Border(bottom=THIN), Alignment(horizontal="left")
            if number_format:
                cell.number_format = number_format
        row += 2
    _widths(sheet, [22, 40])


def _pivot_sheets(book: Workbook, table_frame: pd.DataFrame) -> None:
    axis_fields = {name for _, pivot in PIVOTS.values() for name in (pivot.rows, pivot.columns)}
    cache = excel_pivots.build_cache("DailyStatus", table_frame, axis_fields)
    for sheet_name, (title, pivot) in PIVOTS.items():
        sheet = book.create_sheet(sheet_name, len(book.sheetnames) - 1)  # before Daily data
        sheet["A1"] = title
        sheet["A1"].font = TITLE_FONT
        sheet["A2"] = "A PivotTable over Daily data. If it is empty, enable editing, then Data > Refresh All."
        excel_pivots.add_pivot(sheet, cache, pivot, table_frame, cache_id=1)
        sheet.column_dimensions["A"].width = 18
        for column in range(2, table_frame[pivot.columns].nunique() + 3):
            sheet.column_dimensions[get_column_letter(column)].width = 17


def save_reproducibly(book: Workbook, path: Path) -> Path:
    """Same workbook, same bytes: openpyxl otherwise stamps the time of saving into the file."""
    stamp = book.properties.modified
    buffer = io.BytesIO()
    book.save(buffer)
    with zipfile.ZipFile(buffer) as source:
        parts = [(info.filename, source.read(info.filename)) for info in source.infolist()]
    with zipfile.ZipFile(path, "w") as target:
        for name, content in parts:
            if name == "docProps/core.xml":
                content = re.sub(rb"(<dcterms:modified[^>]*>)[^<]*",
                                 rb"\g<1>" + f"{stamp:%Y-%m-%dT%H:%M:%S}Z".encode(), content)
            info = zipfile.ZipInfo(name, date_time=stamp.timetuple()[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            target.writestr(info, content)
    return path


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
        "Athlete lookup: pick an athlete and a date (XLOOKUP and INDEX/MATCH).",
        "Athlete summary: season view per athlete, calculated live from Daily data.",
        "Test signals: latest result per athlete and test, against their own baseline.",
        "Alert quality: how well each scoring design finds disrupted days.",
        "Pivot - status and Pivot - load: PivotTables over Daily data.",
        "Daily data: one row per athlete per day, as the Excel table DailyStatus.",
        "",
        "To refresh: run the pipeline again, or see excel/README.md in the project for Power Query.",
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
    ordered = ordered.assign(
        month=ordered["date"].dt.strftime("%Y-%m"),
        lookup_key=[_lookup_key(a, d) for a, d in zip(ordered["athlete_id"], ordered["date"], strict=True)],
    )
    table_frame = ordered[[c for c, _ in DAILY_COLUMNS]].rename(columns=dict(DAILY_COLUMNS))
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
    _widths(data, [12, 11, 10, 8, 18, 36, 11, 9, 9, 10, 15, 9, 11, 9, 13])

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
    signals.cell(row=1, column=11, value="Lookup key").fill = HEADER_FILL
    signals.cell(row=1, column=11).font = HEADER_FONT
    for row, record in enumerate(latest.itertuples(index=False), start=2):
        signals.cell(row=row, column=11,
                     value=f"{record.athlete_id}|{record.test_name}|{record.metric_name}|{record.side}")
    for column, (_, _, number_format) in enumerate(columns, start=1):
        if number_format:
            for row in range(2, len(latest) + 2):
                signals.cell(row=row, column=column).number_format = number_format
    for text, color in [("Declined", "F4B8B8"), ("Improved", "CBEBCF")]:
        signals.conditional_formatting.add(
            f"J2:J{len(latest) + 1}",
            CellIsRule(operator="equal", formula=[f'"{text}"'], fill=PatternFill("solid", bgColor=color)),
        )
    signals.auto_filter.ref = f"A1:K{len(latest) + 1}"
    signals.freeze_panes = "B2"
    _widths(signals, [11, 12, 11, 30, 10, 10, 13, 14, 22, 18, 44])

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

    queue = action_queue(daily, as_of)
    default_athlete = queue["athlete_id"].iloc[0] if len(queue) else roster["athlete_id"].iloc[0]
    _athlete_lookup(book, 2, span, len(roster), len(latest), default_athlete, daily["date"].min(), as_of)
    _pivot_sheets(book, table_frame)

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
    as_of: pd.Timestamp | None = None,
) -> Path:
    daily = pd.read_csv(processed_dir / "daily_status.csv", parse_dates=["date"])
    tests = pd.read_csv(processed_dir / "testing_change_analysis.csv", parse_dates=["date"])
    if as_of is not None:  # the workbook as it would have looked that day
        daily, tests = daily[daily["date"] <= as_of], tests[tests["date"] <= as_of]
    comparison = reports_dir / "alert_quality" / "method_comparison.csv"
    methods = pd.read_csv(comparison) if comparison.exists() else None
    output_path = output_path or reports_dir / "performance_workbook.xlsx"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    return save_reproducibly(build_workbook(daily, tests, methods), output_path)


if __name__ == "__main__":
    print(build())
