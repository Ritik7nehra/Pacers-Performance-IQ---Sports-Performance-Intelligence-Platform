"""Write docs/DATA_MODEL.md: table diagrams, grains and keys.

Keys and relationships are read from the SQLite schema and from the dbt tests, so
every line in a diagram is a rule that something enforces. Only the wording of the
pandas and source grains is written here. A test regenerates the document and
compares it with the committed copy.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from pathlib import Path

import yaml

from src.paths import DATABASE_PATH, DBT_DIR, REPORTS_DIR, ROOT

# One row per ... for the tables whose keys are declared in sql/01_schema.sql.
SOURCE_GRAINS = {
    "dim_athlete": "athlete",
    "dim_date": "calendar day of the season",
    "dim_game": "scheduled game",
    "fact_session": "athlete and day",
    "fact_wellness": "athlete and day",
    "fact_test_trial": "test session, metric and trial",
    "fact_movement_trial": "movement trial",
    "fact_game_performance": "athlete and game",
}
# The pandas marts are plain tables, so their keys are stated here and checked against the data by a test.
MART_GRAINS: dict[str, tuple[str, tuple[str, ...]]] = {
    "mart_daily_status": ("athlete and day", ("date", "athlete_id")),
    "mart_team_daily": ("day", ("date",)),
    "mart_test_session": ("test session, metric and side", ("test_session_id", "metric_name", "side")),
    "mart_test_change": ("test session, metric and side", ("test_session_id", "metric_name", "side")),
    "mart_test_reliability": ("test, metric and position group", ("test_name", "metric_name", "position_group")),
    "mart_movement_session": ("athlete, screening day, movement and camera view",
                              ("date", "athlete_id", "movement_type", "camera_view")),
    "mart_game_readiness": ("athlete and game", ("game_id", "athlete_id")),
    "audit_data_quality": ("dataset", ("dataset",)),
    "meta_data_catalog": ("warehouse table", ("table_name",)),
}


def _quoted(columns) -> str:
    return ", ".join(f"`{column}`" for column in columns)


def source_tables(database: Path) -> list[dict]:
    """Primary keys, unique sets, foreign keys and row counts, as the database declares them."""
    if not database.exists():
        raise FileNotFoundError(f"No warehouse at {database}. Run `python -m src.run_pipeline`.")
    tables = []
    with closing(sqlite3.connect(database)) as connection:
        for name in SOURCE_GRAINS:
            columns = connection.execute(f"PRAGMA table_info({name})").fetchall()
            types = {row[1]: row[2] for row in columns}
            primary = [row[1] for row in sorted(columns, key=lambda r: r[5]) if row[5]]
            unique = [
                [item[2] for item in connection.execute(f"PRAGMA index_info({index[1]})")]
                for index in connection.execute(f"PRAGMA index_list({name})").fetchall()
                if index[3] == "u"
            ]
            foreign = sorted(
                ((row[3], row[2], row[4]) for row in connection.execute(f"PRAGMA foreign_key_list({name})")),
                key=lambda item: (item[1], item[0]),
            )
            nullable = {row[1] for row in columns if not row[3] and not row[5]}
            rows = connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            tables.append({"name": name, "types": types, "primary": primary, "unique": unique,
                           "foreign": foreign, "nullable": nullable, "rows": rows})
    return tables


def dbt_marts(dbt_dir: Path = DBT_DIR) -> list[dict]:
    """Grain, key and tested relationships of each dbt mart, from models/marts/_marts.yml."""
    document = yaml.safe_load((dbt_dir / "models" / "marts" / "_marts.yml").read_text(encoding="utf-8"))
    marts = []
    for model in document["models"]:
        key: list[str] = []
        for test in model.get("data_tests", []):
            key = test["unique_combination"]["arguments"]["columns"]
        links, unique = [], []
        for column in model.get("columns", []):
            for test in column.get("data_tests", []):
                if test == "unique":
                    unique.append(column["name"])
                elif isinstance(test, dict) and "relationships" in test:
                    target = test["relationships"]["arguments"]
                    links.append((column["name"], re.search(r"ref\('(\w+)'\)", target["to"]).group(1),
                                  target["field"]))
        key = key or unique[:1]
        grain = " ".join(model["description"].split()).split(". ")[0].rstrip(".")
        marts.append({"name": model["name"], "grain": grain.removeprefix("One row per "), "key": key,
                      "unique": unique, "links": links})
    return marts


def dbt_edges(dbt_dir: Path = DBT_DIR) -> list[tuple[str, str]]:
    """(input, model) pairs from the ref() and source() calls in the model files."""
    edges = []
    for path in sorted((dbt_dir / "models").rglob("*.sql")):
        sql = path.read_text(encoding="utf-8")
        inputs = re.findall(r"\bref\('(\w+)'\)", sql)
        inputs += [f"clean_{name}" for name in re.findall(r"source\('clean', '(\w+)'\)", sql)]
        edges += [(name, path.stem) for name in sorted(set(inputs))]
    return edges


def _entity(name: str, fields: list[tuple[str, str, str]]) -> str:
    lines = "\n".join(f"        {kind} {column}{' ' + marks if marks else ''}" for kind, column, marks in fields)
    return f"    {name} {{\n{lines}\n    }}"


def source_diagram(tables: list[dict]) -> str:
    lines = ["erDiagram"]
    for table in tables:
        for column, parent, _ in table["foreign"]:
            # One-to-one when the column is unique on its own; optional when it may be empty.
            child = "o|" if [column] in [table["primary"], *table["unique"]] else "o{"
            left = "|o" if column in table["nullable"] else "||"
            lines.append(f"    {parent} {left}--{child} {table['name']} : {column}")
    for table in tables:
        foreign = {column for column, _, _ in table["foreign"]}
        keys = [*table["primary"], *[c for c in sorted(foreign) if c not in table["primary"]]]
        fields = []
        for column in keys:
            marks = [mark for mark, members in [("PK", table["primary"]), ("FK", foreign)] if column in members]
            fields.append((table["types"][column].lower(), column, ", ".join(marks)))
        lines.append(_entity(table["name"], fields))
    return "\n".join(lines)


def mart_diagram(marts: list[dict]) -> str:
    lines = ["erDiagram"]
    for mart in marts:
        for column, parent, _ in mart["links"]:
            child = "o|" if mart["key"] == [column] or column in mart["unique"] else "o{"
            lines.append(f"    {parent} ||--{child} {mart['name']} : {column}")
    for mart in marts:
        foreign = {column for column, _, _ in mart["links"]}
        fields = []
        for column in [*mart["key"], *sorted(foreign - set(mart["key"]))]:
            marks = [mark for mark, members in [("PK", mart["key"]), ("FK", foreign)] if column in members]
            kind = "date" if column == "date" else "text"
            fields.append((kind, column, ", ".join(marks)))
        lines.append(_entity(mart["name"], fields))
    return "\n".join(lines)


def model_diagram(edges: list[tuple[str, str]]) -> str:
    return "\n".join(["flowchart LR", *[f"    {source} --> {model}" for source, model in edges]])


def render(database: Path = DATABASE_PATH, dbt_dir: Path = DBT_DIR) -> str:
    tables, marts = source_tables(database), dbt_marts(dbt_dir)
    source_rows = "\n".join(
        f"| `{t['name']}` | {SOURCE_GRAINS[t['name']]} | {_quoted(t['primary'])} | "
        f"{'; '.join(_quoted(u) for u in t['unique']) or '—'} | "
        f"{', '.join(f'`{c}` → `{p}`' for c, p, _ in t['foreign']) or '—'} | {t['rows']:,} |"
        for t in tables
    )
    mart_rows = "\n".join(f"| `{m['name']}` | {m['grain']} | {_quoted(m['key'])} |" for m in marts)
    pandas_rows = "\n".join(
        f"| `{name}` | {grain} | {_quoted(key)} |" for name, (grain, key) in MART_GRAINS.items()
    )
    return f"""# Data model

<!-- Generated by src/reporting/data_model.py. Do not edit: run `python -m src.run_pipeline`. -->

All data is synthetic. There are two warehouses built from the same cleaned files:

- `warehouse.sqlite`: the source tables with enforced keys, plus the tables pandas calculates. The dashboard reads it.
- `warehouse.duckdb`: the dbt models in staging, intermediate and marts layers. The SQL library and workbench read it.

The daily score, movement summaries and player-games are calculated in both, and dbt tests fail if they differ.

## Source tables (SQLite)

`dim_` tables describe things; `fact_` tables record what happened. Keys are enforced by the database.

```mermaid
{source_diagram(tables)}
```

| Table | One row per | Primary key | Also unique | Foreign keys | Rows |
|---|---|---|---|---|---:|
{source_rows}

## Marts (dbt, DuckDB)

A star schema: facts and summaries join to `dim_athlete`, `dim_date` and `dim_game`. Every line below is a dbt
`relationships` test, and every key a uniqueness test.

```mermaid
{mart_diagram(marts)}
```

| Model | One row per | Key |
|---|---|---|
{mart_rows}

## What each dbt model is built from

```mermaid
{model_diagram(dbt_edges(dbt_dir))}
```

## Calculated tables (SQLite)

Written by pandas in `src/feature_engineering.py`.

| Table | One row per | Key |
|---|---|---|
{pandas_rows}

## Modelling choices and limits

- **The grain is stated before the measures.** A fact never mixes levels: trials are kept as trials, and
  summaries are separate models.
- **Readiness is pre-game.** Player-games join to what was known that morning, so game output cannot leak into it.
- **No slowly changing dimensions.** An athlete's position and role are fixed for the season; a real roster would
  need dated history.
- **Team totals are too high for real basketball.** The simulator does not limit a team to 240 minutes a game, so
  `mart_game_team.team_minutes` runs well above it. Use team totals to show the method, not as realistic numbers.
- **No shot attempts are simulated,** so team eFG% is weighted by minutes rather than by shots.
"""


def build(reports_dir: Path = REPORTS_DIR, database: Path = DATABASE_PATH, document: Path | None = None) -> Path:
    # As with the data-flow document, only a full run may replace the committed copy.
    if document is None:
        document = ROOT / "docs" / "DATA_MODEL.md" if reports_dir == REPORTS_DIR else reports_dir / "DATA_MODEL.md"
    document.parent.mkdir(parents=True, exist_ok=True)
    document.write_text(render(database), encoding="utf-8")
    return document


if __name__ == "__main__":
    print(build())
