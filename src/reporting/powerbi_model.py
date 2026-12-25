"""Generate the Power BI project (PBIP/TMDL) over the CSVs written by powerbi_export.

The model is code: column lists come from the export, so the two cannot drift.
Run ``python -m src.reporting.powerbi_model`` after changing either.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from src.paths import ROOT
from src.reporting import theme
from src.reporting.powerbi_export import TABLES

NAME = "PacersPerformanceIQ"
POWERBI_DIR = ROOT / "powerbi"

TEXT = {
    "athlete_id", "display_name", "position_group", "role_tier", "dominant_side", "month_name", "day_name",
    "session_type", "readiness_status", "top_contributing_factor", "data_confidence", "test_name", "metric_name",
    "side", "change_signal", "game_id", "location", "method", "label",
}
WHOLE = {"year", "month", "iso_week", "day_of_week", "is_game_day", "survey_complete", "exceeds_threshold"}
KEYS = {"dim_athlete": "athlete_id", "dim_date": "date"}
RELATIONSHIPS = [
    (fact, column, dimension, column)
    for fact in ("fct_daily_readiness", "fct_test_change", "fct_player_game")
    for dimension, column in (("dim_athlete", "athlete_id"), ("dim_date", "date"))
]

# table -> [(measure, DAX, format string, folder, description)]
_FLAGGED = 'fct_daily_readiness[readiness_status] IN {"Monitor", "Discuss"}'
MEASURES: dict[str, list[tuple[str, str, str, str, str]]] = {
    "fct_daily_readiness": [
        ("Latest date", "MAX(fct_daily_readiness[date])", "dd mmm yyyy", "Morning",
         "Most recent morning in the current filter."),
        ("Discuss today",
         'VAR d = [Latest date]\nRETURN CALCULATE(DISTINCTCOUNT(fct_daily_readiness[athlete_id]), '
         'fct_daily_readiness[date] = d, fct_daily_readiness[readiness_status] = "Discuss") + 0',
         "0", "Morning", "Athletes in Discuss on the latest morning."),
        ("Monitor today",
         'VAR d = [Latest date]\nRETURN CALCULATE(DISTINCTCOUNT(fct_daily_readiness[athlete_id]), '
         'fct_daily_readiness[date] = d, fct_daily_readiness[readiness_status] = "Monitor") + 0',
         "0", "Morning", "Athletes in Monitor on the latest morning."),
        ("Mean readiness", "AVERAGE(fct_daily_readiness[readiness_score])", "0.0", "Morning",
         "Average score; days still building a baseline are blank and excluded."),
        ("Survey completion", "AVERAGE(fct_daily_readiness[survey_complete])", "0.0%", "Data quality",
         "Share of athlete-days with a completed wellness survey."),
        ("Scored athlete-days",
         'CALCULATE(COUNTROWS(fct_daily_readiness), fct_daily_readiness[readiness_status] <> "Building baseline")',
         "#,0", "Alerts", "Athlete-days with enough history to score."),
        ("Flagged athlete-days", f"CALCULATE(COUNTROWS(fct_daily_readiness), {_FLAGGED})", "#,0", "Alerts",
         "Athlete-days in Monitor or Discuss."),
        ("Alert rate", "DIVIDE([Flagged athlete-days], [Scored athlete-days])", "0.0%", "Alerts",
         "Share of scored athlete-days that were flagged."),
        ("Alert rate 7d", "VAR d = [Latest date]\nRETURN CALCULATE([Alert rate], DATESINPERIOD(dim_date[date], d, -7, DAY))",
         "0.0%", "Alerts", "Alert rate over the last seven days."),
        ("Alert rate prior 7d",
         "VAR d = [Latest date]\nRETURN CALCULATE([Alert rate], DATESINPERIOD(dim_date[date], d - 7, -7, DAY))",
         "0.0%", "Alerts", "Alert rate over the seven days before that."),
        ("Alert rate change", "[Alert rate 7d] - [Alert rate prior 7d]", "+0.0%;-0.0%;0.0%", "Alerts",
         "Week-over-week change in alert rate."),
        ("External load", "SUM(fct_daily_readiness[external_load_au])", "#,0", "Load", "Total external load (AU)."),
    ],
    "fct_test_change": [
        ("Evaluated sessions",
         'CALCULATE(COUNTROWS(fct_test_change), fct_test_change[change_signal] <> "Building baseline")',
         "#,0", "Testing", "Test results with enough history to judge."),
        ("Real changes", "CALCULATE(COUNTROWS(fct_test_change), fct_test_change[exceeds_threshold] = 1) + 0",
         "#,0", "Testing", "Results outside the athlete's prediction interval."),
        ("Real change rate", "DIVIDE([Real changes], [Evaluated sessions])", "0.0%", "Testing",
         "Should sit near 10% when nothing is happening."),
    ],
    "fct_player_game": [
        ("Player games", "COUNTROWS(fct_player_game)", "#,0", "Performance", "Appearances."),
        ("Performance per 36", "AVERAGE(fct_player_game[performance_index_per36])", "0.0", "Performance",
         "Descriptive index, not a causal measure."),
        ("Mean game eFG", "AVERAGE(fct_player_game[efg_pct])", "0.0%", "Performance",
         "Unweighted mean of game-level effective field-goal percentage."),
    ],
}


def column_type(column: str) -> str:
    if column == "date":
        return "dateTime"
    if column in TEXT:
        return "string"
    return "int64" if column in WHOLE else "double"


def _quoted(name: str) -> str:
    return f"'{name}'" if " " in name else name


def table_tmdl(table: str) -> str:
    lines = [f"table {table}"]
    if table == "dim_date":
        lines.append("\tdataCategory: Time")
    for measure, dax, fmt, folder, description in MEASURES.get(table, []):
        lines += ["", f"\t/// {description}"]
        if "\n" in dax:
            lines.append(f"\tmeasure {_quoted(measure)} =")
            lines += [f"\t\t\t{part}" for part in dax.split("\n")]
        else:
            lines.append(f"\tmeasure {_quoted(measure)} = {dax}")
        lines += [f"\t\tformatString: {fmt}", f"\t\tdisplayFolder: {folder}"]
    for column in TABLES[table]:
        kind = column_type(column)
        lines += ["", f"\tcolumn {column}", f"\t\tdataType: {kind}"]
        if KEYS.get(table) == column:
            lines.append("\t\tisKey")
        if kind == "dateTime":
            lines.append("\t\tformatString: dd mmm yyyy")
        lines += [f"\t\tsourceColumn: {column}", "\t\tsummarizeBy: none"]

    m_types = {"dateTime": "type date", "string": "type text", "int64": "Int64.Type", "double": "type number"}
    typed = ", ".join(f'{{"{c}", {m_types[column_type(c)]}}}' for c in TABLES[table])
    query = [
        "let",
        f'    Source = Csv.Document(File.Contents(DataFolder & "{table}.csv"), '
        f"[Delimiter=\",\", Columns={len(TABLES[table])}, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),",
        "    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
        f'    Typed = Table.TransformColumnTypes(Headers, {{{typed}}}, "en-US")',
        "in",
        "    Typed",
    ]
    lines += ["", f"\tpartition {table} = m", "\t\tmode: import", "\t\tsource ="]
    lines += [f"\t\t\t\t{part}" for part in query]
    return "\n".join(lines) + "\n"


def files() -> dict[str, str]:
    """Every file of the Power BI project, keyed by path relative to powerbi/."""
    model = f"{NAME}.SemanticModel"
    report = f"{NAME}.Report"
    relationships = []
    for fact, fact_column, dimension, dimension_column in RELATIONSHIPS:
        identifier = uuid.uuid5(uuid.NAMESPACE_URL, f"{NAME}/{fact}.{fact_column}/{dimension}")
        relationships.append(
            f"relationship {identifier}\n\tfromColumn: {fact}.{fact_column}\n\ttoColumn: {dimension}.{dimension_column}\n"
        )
    model_tmdl = (
        "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tsourceQueryCulture: en-US\n\n"
        + "".join(f"ref table {table}\n" for table in TABLES)
    )
    pages = ["Morning board", "Athlete 360", "Testing lab", "Performance bridge", "Alert quality"]
    report_json = {
        "config": json.dumps({"version": "5.43", "activeSectionIndex": 0}),
        "layoutOptimization": 0,
        "sections": [
            {"name": f"ReportSection{i}", "displayName": title, "displayOption": 1, "ordinal": i,
             "config": "{}", "filters": "[]", "width": 1280, "height": 720, "visualContainers": []}
            for i, title in enumerate(pages)
        ],
    }

    def as_json(value: dict) -> str:
        return json.dumps(value, indent=2) + "\n"

    output = {
        f"{NAME}.pbip": as_json({"version": "1.0", "artifacts": [{"report": {"path": report}}],
                                 "settings": {"enableAutoRecovery": True}}),
        f"{model}/definition.pbism": as_json({"version": "4.0", "settings": {}}),
        f"{model}/definition/database.tmdl": f"database {NAME}\n\tcompatibilityLevel: 1567\n",
        f"{model}/definition/model.tmdl": model_tmdl,
        f"{model}/definition/expressions.tmdl": (
            'expression DataFolder = "C:\\PacersPerformanceIQ\\reports\\powerbi\\" '
            'meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
        ),
        f"{model}/definition/relationships.tmdl": "\n".join(relationships),
        f"{report}/definition.pbir": as_json({"version": "4.0",
                                              "datasetReference": {"byPath": {"path": f"../{model}"}}}),
        f"{report}/report.json": as_json(report_json),
        "theme.json": as_json({
            "name": "Performance IQ", "dataColors": theme.CATEGORICAL, "background": theme.SURFACE,
            "foreground": theme.INK, "tableAccent": theme.HEADER, "good": theme.STATUS_COLORS["Normal"],
            "neutral": theme.STATUS_COLORS["Monitor"], "bad": theme.STATUS_COLORS["Discuss"],
        }),
    }
    for table in TABLES:
        output[f"{model}/definition/tables/{table}.tmdl"] = table_tmdl(table)
    return output


def build(output_dir: Path = POWERBI_DIR) -> Path:
    for relative, content in files().items():
        path = output_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return output_dir


if __name__ == "__main__":
    print(build())
