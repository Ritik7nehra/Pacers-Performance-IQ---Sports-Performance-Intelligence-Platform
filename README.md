# Pacers Performance IQ

**Which athletes should performance staff talk to this morning, and how often is that list right?**

An analytics project on a simulated basketball season: messy source files, cleaning, a SQL warehouse, a daily alert
list whose accuracy is measured, and a dashboard and staff reports on top.

**[Open the live dashboard](https://ritik7nehra-pacers-performance-iq---sports-dashboardapp-prcwfh.streamlit.app/)**
(an idle app may take a moment to wake) ·
[![License: MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)

> **Unofficial portfolio project by Ritik Nehra.** Not affiliated with the Indiana Pacers, Pacers Sports &
> Entertainment or the NBA. All data is **synthetic**. Nothing here is medical advice, an injury prediction or a
> participation decision.

![Morning board](docs/screenshots/morning.png)

## Results

An audit of the first version found that the "morning" score used training that had not happened yet, and counted
one jump test as up to eight observations. Both are fixed. Measured on 40 simulated seasons that set no threshold:

| Held-out seasons | Before | After |
|---|---:|---:|
| Athlete-days flagged | 11% | 10% |
| Disrupted days caught | 60% | 64% |
| Flags that were right | 15% | 17% |
| False flags per athlete per week | 0.64 | 0.58 |
| Ranking quality (average precision) | 0.16 | 0.29 |

- The old test-change rule called **56%** of jump sessions a real change. The new one flags about **10%** and covers
  every test type.
- Some things did **not** work: no forecasting model beat an athlete's own 28-day median, combining z-scores did not
  help, and one season is too short to see the planted link between recovery and shooting.

[Executive summary](reports/EXECUTIVE_SUMMARY.md) · [Audit](docs/AUDIT.md) · [Methodology](docs/METHODOLOGY.md)

## Questions it answers

| Question | Where to look |
|---|---|
| Who needs a conversation today, and why? | Morning board · [query 01](sql/analysis/01_morning_action_queue.sql) |
| What changed for this athlete? | Athlete 360 |
| Who has been flagged several days running? | [Query 02](sql/analysis/02_alert_streaks.sql) (gaps and islands) |
| Is this jump result a real change? | Testing lab |
| How often is the list right? | Alert quality |
| What was wrong with the source data? | Data quality · [data flow](docs/DATA_FLOW.md) |
| Does readiness move with game output? | Performance bridge |

The [SQL library](sql/analysis/) has 19 such questions, and the dashboard's SQL workbench runs them.

## Skills shown

| Area | Evidence |
|---|---|
| SQL and modelling | Window functions, pivots, gaps and islands; a [measured speed-up](docs/QUERY_OPTIMIZATION.md); keyed [SQLite schema](sql/01_schema.sql); tested [dbt models](dbt/); [table grains and diagrams](docs/DATA_MODEL.md) |
| Cleaning and quality | Rejected-row log, [data contracts](src/quality/contracts.py), SQL and pandas reconciled row by row |
| Statistics | Reliability and minimal detectable change, mixed models, multiple-testing correction, power analysis, walk-forward validation |
| Reporting | Streamlit, [Excel workbook](excel/) with PivotTables and XLOOKUP, PDF and [weekly report](reports/WEEKLY_REPORT.md), generated [Power BI model](powerbi/) and Power Query files (see Limits) |
| Engineering | One-command pipeline, tests, CI, Docker |

## How it works

```mermaid
flowchart LR
    RAW["Messy synthetic exports"] --> CL["Cleaning<br/>rejected-row log"]
    CL --> SRC["Clean tables"]
    SRC --> DC["Data contracts"]
    DC --> PY["pandas marts"]
    PY --> LITE[("SQLite<br/>keyed warehouse")]
    SRC --> DBT[("DuckDB + dbt")]
    DBT <-. "row-by-row reconciliation" .-> PY
    PY --> AN["Alert evaluation<br/>statistics"]
    LITE --> UI["Streamlit app"]
    DBT --> UI
    AN --> UI
    PY --> OUT["Excel · PDF · HTML · Power BI"]
    AN --> OUT
```

The simulator's answer key (which days were deliberately disrupted) is stored apart. Cleaning and scoring never read
it, and a test enforces that.

## Run it

Python 3.11 to 3.13.

```bash
git clone https://github.com/Ritik7nehra/Pacers-Performance-IQ---Sports-Performance-Intelligence-Platform.git ppiq
cd ppiq && python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.run_pipeline          # about two minutes
streamlit run dashboard/app.py
```

Or `docker compose up --build`, then open <http://localhost:8501>. To host it on Streamlit Community Cloud, set the
main file to `dashboard/app.py` and Python to 3.12; no secrets are needed, and the first visit builds the data.

## Test evidence

[CI](https://github.com/Ritik7nehra/Pacers-Performance-IQ---Sports-Performance-Intelligence-Platform/actions/workflows/ci.yml)
runs lint and 206 tests on Python 3.11, 3.12 and 3.13, the three [notebooks](notebooks/), the R reliability script
and a Docker build. Among the things the tests hold:

- the morning score ignores everything that had not happened yet
- the SQL and pandas versions of the score agree on every athlete-day
- the SQL workbench refuses writes and file access
- a fresh checkout builds its own data on the first visit

```bash
pip install -r requirements-dev.txt && ruff check . && pytest
```

Excel's PivotTables and one lookup were also [checked by hand](excel/README.md#what-has-been-tested).

## Documentation

[Data dictionary](docs/DATA_DICTIONARY.md) · [Data model](docs/DATA_MODEL.md) · [KPI definitions](docs/KPI_CATALOG.md) ·
[Data flow](docs/DATA_FLOW.md) · [Validation and ethics](docs/VALIDATION_AND_ETHICS.md) ·
[Excel](excel/README.md) · [Power BI](docs/POWER_BI_BUILD.md) · [Public game data](data/public_nba/README.md) ·
[Movement video script](models/README.md)

## Limits

- Results test the scoring logic against a simulator. They say nothing about real athletes or injury.
- The mess in the source files was added on purpose and can all be recovered, so catching it does not show that the
  cleaning would handle a real feed.
- Disruptions are one-day wellness disruptions, so self-report factors look especially strong.
- Precision is low because disrupted days are rare (2.7%). A flag means *ask*, not *decide*.
- Not run: the Power Query files, the Power BI project in Power BI Desktop, the movement video script (movement
  figures are simulated) and the scheduled weekly report.
- Known simulator flaws: team minutes run about 277 a game instead of 240, and every movement screen comes out
  "Within recent pattern".
- The SQL workbench limits run time, rows and working memory, but not the size of a single value, so a visitor to a
  hosted copy could write a query that makes it restart. It cannot read or change files.
- A real deployment needs access control, consent, retention rules and prospective validation.

## Who did what

Ritik Nehra owns the project, published the first version in July 2026 and set the goals for the rebuild.
The rebuild (audit, scoring fixes, SQL and dbt layers, alert evaluation, statistics, dashboard, reports, tests
and documentation) was written with AI assistance (Claude Code). The git history keeps the original source as
its own commit, so the two can be compared.

## Author

**Ritik Nehra**, MS Computer Science, Indiana University Indianapolis ·
[github.com/Ritik7nehra](https://github.com/Ritik7nehra)

Released under the [MIT License](LICENSE).
