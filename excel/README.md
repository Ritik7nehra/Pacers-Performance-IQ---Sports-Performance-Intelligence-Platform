# Excel workbook and Power Query

All data is synthetic.

## The workbook

`reports/performance_workbook.xlsx` is written by the pipeline
([`src/reporting/excel_report.py`](../src/reporting/excel_report.py)). Change the two shaded cells on
**Athlete lookup**; the rest follows.

| Sheet | What it shows | Excel feature |
|---|---|---|
| Morning board | Who to check in with on the latest day | `COUNTIF`, `AVERAGE`, conditional formatting |
| Athlete lookup | One athlete on one date, and their latest jump test | `XLOOKUP`, `INDEX`/`MATCH`, data validation |
| Athlete summary | Season figures per athlete | `COUNTIFS`, `AVERAGEIFS` |
| Test signals | Latest result per athlete and test | Filters |
| Pivot - status | Athlete-days by athlete and status | PivotTable |
| Pivot - load | Average external load by position and month | PivotTable |
| Daily data | One row per athlete per day | Excel table `DailyStatus` |

`XLOOKUP` needs Microsoft 365 or Excel 2021 or later.

## Refreshing

1. Rebuild the data and the workbook from the project folder:

   ```bash
   python -m src.run_pipeline
   ```

2. Open `reports/performance_workbook.xlsx`. The PivotTables are built when the file opens.
3. If a PivotTable is empty, click **Enable Editing**, then **Data → Refresh All**.

The formulas and PivotTables read the `DailyStatus` table inside the file. If you paste new rows onto the end of
that table, **Refresh All** updates the PivotTables; the formulas point at fixed row ranges, so rebuild the file
to extend them.

## Power Query

The queries are kept as text in [`power_query/`](power_query/). The workbook the pipeline writes does not
contain them: you add them once, and Excel keeps them in your saved copy. Save that copy under another name,
because the pipeline overwrites `performance_workbook.xlsx`.

| File | Query name | What it does |
|---|---|---|
| `DataFolder.pq` | `DataFolder` | The path to the project's `data` folder |
| `Wellness_Clean.pq` | `Wellness_Clean` | Cleans the messy wellness export: IDs, three date layouts, decimal commas, minutes typed as hours, duplicates |
| `Wellness_Check.pq` | `Wellness_Check` | Compares that result with the Python pipeline's, row by row |
| `Athlete_Week.pq` | `Athlete_Week` | Groups `DailyStatus` by athlete and week, then merges in each season mean |

To add them:

1. Run the pipeline first, so `data/raw/` and `data/clean/` exist.
2. Open the workbook. **Data → Get Data → Launch Power Query Editor**.
3. **New Source → Blank Query**, then **Home → Advanced Editor**. Paste one file, and name the query as in the
   table. Do `DataFolder` first and change its path to yours.
4. **Close & Load**. To re-run later, **Data → Refresh All**.

Menu names differ a little between Windows and Mac. If Excel reports a *Formula.Firewall* message, set
**Query Options → Privacy → Ignore the Privacy Levels** for this workbook; every source here is a local
synthetic file.

`Wellness_Check` should show 0 on its last two lines.

## What has been tested

- The formulas are recalculated in the automated tests and compared with pandas.
- The tests check that the PivotTables are wired to `DailyStatus`. **The workbook has not yet been opened in
  Excel, so the PivotTables have not been seen on screen.**
- **The Power Query files have not been run.** The tests only check that the columns and files they name exist.
