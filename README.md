# Pacers Performance IQ

**Which athletes should performance staff talk to this morning, and how often is that list right?**

An end-to-end analytics project on a simulated basketball season: cleaning of deliberately messy source files,
data contracts, a SQL warehouse, dbt models, a measured alerting system, statistics, a dashboard and staff reports.

[![License: MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)

**[Open the live dashboard](https://ritik7nehra-pacers-performance-iq---sports-dashboardapp-prcwfh.streamlit.app/)** (synthetic data, on Streamlit Community Cloud; an idle app may take a
moment to wake).

> **Unofficial portfolio project by Ritik Nehra.** Not affiliated with the Indiana Pacers, Pacers Sports &
> Entertainment or the NBA. All athlete, testing, wellness, movement and game data are **synthetic**. Nothing here
> is medical advice, an injury prediction or a participation decision.

![Morning board](docs/screenshots/morning.png)

## Headline results

An audit of the first version found that the "morning" score used training that had not happened yet, and counted
one jump test as up to eight observations. Both are fixed, and the effect is measured on 40 simulated seasons that
were not used to set any threshold.

| Held-out seasons, configured thresholds | Before | After |
|---|---:|---:|
| Athlete-days flagged | 11% | 10% |
| Disrupted days caught | 60% | 64% |
| Flags that were right | 15% | 17% |
| False flags per athlete per week | 0.64 | 0.58 |
| Ranking quality (average precision) | 0.16 | 0.29 |

Other findings, including the ones that did not go the hoped way:

- The test-change rule called **56%** of jump sessions a real change and never evaluated sprint, strength or
  change-of-direction tests. A prediction-interval rule flags about **10%** and covers every test.
- **No machine-learning model** reliably beat an athlete's own 28-day median when forecasting next-morning
  fatigue, so none is deployed.
- The planted link between recovery and shooting efficiency **cannot be seen reliably in one season**
  (about 1,058 player-games are needed; a season has 712).
- Combining z-scores instead of averaging them, the working hypothesis, **did not help**.

Full write-up: [executive summary](reports/EXECUTIVE_SUMMARY.md) · [audit](docs/AUDIT.md) ·
[methodology](docs/METHODOLOGY.md)

![Alert quality](docs/screenshots/alert_quality.png)

## What it demonstrates

| Analyst skill | Evidence in this repository |
|---|---|
| SQL | [19 business questions](sql/analysis/) using window functions, gaps-and-islands, pivots and missing-data checks; one [measured speed-up](docs/QUERY_OPTIMIZATION.md); keyed [SQLite schema](sql/01_schema.sql) |
| Data modelling | [dbt project](dbt/) on DuckDB: staging → intermediate → marts, with data tests; [table diagrams and grains](docs/DATA_MODEL.md) and a [KPI list](docs/KPI_CATALOG.md) |
| Data cleaning | Messy synthetic exports (duplicates, mixed dates, wrong units) [cleaned](src/quality/cleaning.py), with a rejected-row log and a generated [data-flow document](docs/DATA_FLOW.md) |
| Data quality | [pandera contracts](src/quality/contracts.py), foreign keys, a no-look-ahead test, and a row-by-row reconciliation of SQL against pandas |
| Statistics | ICC, standard error, minimal detectable change, mixed models, Benjamini-Hochberg, power analysis |
| Evaluation design | Fixed alert budget, separate tuning and evaluation seasons, bootstrap intervals, sensitivity analyses |
| Machine learning | Walk-forward validation against a simple baseline |
| BI and reporting | Streamlit app; generated [Power BI model](powerbi/) with DAX (not yet opened in Power BI Desktop); [Excel workbook](excel/) with PivotTables and XLOOKUP (PivotTables and one lookup checked in Excel for Mac), plus Power Query files (not yet run); PDF morning report; [weekly report](reports/WEEKLY_REPORT.md) on a GitHub schedule (not yet run); standalone HTML |
| Communication | [Three executed notebooks](notebooks/), a generated executive summary, plain-language limits |
| Engineering | Tests, lint and a one-command pipeline; CI on Python 3.11 to 3.13 that also runs the notebooks, the R script and a Docker build |

## Quick start

Python 3.11 to 3.13, all three tested in CI. Some dependencies do not install on 3.15 yet.

```bash
git clone https://github.com/Ritik7nehra/Pacers-Performance-IQ---Sports-Performance-Intelligence-Platform.git ppiq
```

```bash
cd ppiq && python3.13 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
```

```bash
python -m src.run_pipeline
```

```bash
streamlit run dashboard/app.py
```

The pipeline takes about two minutes on a recent laptop. `--quick` runs far fewer simulated seasons and writes to
`outputs/quick_reports/` so it cannot overwrite the full results. CI builds the Docker image and checks that it answers. To run it:
`docker compose up --build`, then open <http://localhost:8501>.

To host the dashboard on Streamlit Community Cloud, set the main file to `dashboard/app.py` and Python to 3.12.
No secrets are needed. The first visit builds the synthetic data before the first page appears.

For development:

```bash
pip install -r requirements-dev.txt && ruff check . && pytest
```

## Architecture

```mermaid
flowchart LR
    RAW["Messy synthetic exports<br/>sessions · wellness · test trials<br/>movement · games"] --> CL["Cleaning<br/>rejected-row log"]
    CL --> SRC["Clean tables"]
    SRC --> DC["Data contracts<br/>(pandera)"]
    DC --> PY["pandas marts"]
    PY --> LITE[("SQLite<br/>PK / FK warehouse")]
    SRC --> DBT[("DuckDB + dbt<br/>staging → marts")]
    DBT <-. "row-by-row reconciliation" .-> PY
    PY --> AN["Alert evaluation<br/>statistics · forecast"]
    LITE --> UI["Streamlit app"]
    DBT --> UI
    AN --> UI
    PY --> OUT["PDF · Excel · HTML · memo"]
    PY --> PBI["Power BI model"]
    AN --> OUT
```

[Data flow and lineage](docs/DATA_FLOW.md) gives the row counts, rejection reasons and cleaning rules of the last
run.

The simulator's answer key (which days were deliberately disrupted, and which problems were added to the source
files) is written to a separate folder that cleaning and scoring never read, and a test enforces that.

## The dashboard

| Page | Question it answers |
|---|---|
| Morning board | Who needs a conversation today, and why? |
| Athlete 360 | What changed for this athlete, and which factors moved the score? |
| Testing lab | Is this test result outside the athlete's ordinary variation? Can the measure be trusted? |
| Movement | What did the latest screen show? |
| Performance bridge | Does readiness move with game output, within an athlete or only between athletes? |
| Alert quality | How often is the list right, and what would a bigger list buy? |
| Statistics and forecasting | Can the methods recover known effects? Does any model beat the baseline? |
| SQL workbench | Run read-only SQL against the marts, starting from the library |
| Data quality | What was rejected or changed, and did every contract pass? |
| Reports | Download the PDF, workbook, summaries and Power BI tables |

Most pages have a box that says what each number means and what not to use it for.

![Athlete 360](docs/screenshots/athlete.png)

## Repository layout

```text
config/settings.yaml   every threshold, window and weight
src/                   simulator, cleaning, contracts, features, warehouse, analysis, reporting
data/                  raw (as received) → clean → processed, plus quality records; rebuilt, not committed
dbt/                   DuckDB models and data tests
sql/                   SQLite schema and views; analysis/ question library; optimization/ speed-up example
dashboard/             Streamlit app
notebooks/             data audit, alert quality, statistics
powerbi/               PBIP project (semantic model, measures, theme)
excel/                 Power Query files and how to refresh the workbook
reports/               generated results, committed so they can be read on GitHub
tests/                 unit, pipeline, dbt, SQL-safety and dashboard tests
r/                     ICC / SEM reliability script
docs/                  data flow, data model, methodology, audit, data dictionary, KPI catalog
```

## Optional modules

**R reliability script** (runs in CI; needs R and the pipeline's data):

```bash
Rscript r/test_reliability.R
```

**Movement video analysis** with MediaPipe is included but has never been run on a video. The movement figures
in this project are simulated. To try it, install `requirements-biomechanics.txt`, add a pose model as described
in [models/README.md](models/README.md), then run `python -m src.biomechanics.pose_assessment --help`.

**Power BI**: see [docs/POWER_BI_BUILD.md](docs/POWER_BI_BUILD.md).

**Public game data**: see [data/public_nba/README.md](data/public_nba/README.md).

## Limits

- Results test the scoring logic against a simulator. They say nothing about real athletes or injury.
- The messy source files are made messy on purpose, and every added problem is recoverable. Catching them all
  shows the cleaning rules work as written, not that they would handle any real feed.
- Disruptions are one-day wellness disruptions, so self-report factors look especially strong.
- Precision is low because disrupted days are rare (2.7%). A flag means *ask*, not *decide*.
- The Power BI project is generated and structurally tested, but has not been opened in Power BI Desktop.
- The video script, the Power Query files and the scheduled weekly report have not been run.
- The SQL workbench caps run time, rows and DuckDB's working memory, but not the size of a single value, so a
  visitor to a hosted copy could write a query that makes it restart. It cannot read or change files.
- A real deployment needs access control, consent, retention rules and prospective validation:
  see [validation and ethics](docs/VALIDATION_AND_ETHICS.md).

## Who did what

Ritik Nehra owns the project, published the first version in July 2026 and set the goals for the rebuild.
The rebuild (audit, scoring fixes, SQL and dbt layers, alert evaluation, statistics, dashboard, reports, tests
and documentation) was written with AI assistance (Claude Code). The git history keeps the original source as
its own commit, so the two can be compared.

## Author

**Ritik Nehra**, MS Computer Science, Indiana University Indianapolis ·
[github.com/Ritik7nehra](https://github.com/Ritik7nehra)

Released under the [MIT License](LICENSE).
