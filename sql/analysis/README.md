# SQL analysis library

Each file answers one staff question against the dbt marts in `warehouse.duckdb`.
The header comment names the question and the SQL techniques used. All of them
run in the test suite (`tests/test_warehouse_sql.py`).

```bash
python -m src.run_pipeline          # builds warehouse.duckdb
duckdb warehouse.duckdb < sql/analysis/02_alert_streaks.sql   # needs the DuckDB CLI; or use the SQL workbench page
```

| File | Question | Techniques |
|---|---|---|
| 01 | Who needs a conversation this morning? | ordering by CASE |
| 02 | Who has been flagged several days running? | gaps and islands |
| 03 | Whose recent load is unusual for them? | QUALIFY, ratios |
| 04 | How did weekly readiness move? | LAG |
| 05 | Where does a jump sit within position group? | PERCENT_RANK |
| 06 | How is load split by position? | pivot with FILTER |
| 07 | Whose survey compliance is slipping? | HAVING on rates |
| 08 | How close is each athlete to their best jump? | running MAX |
| 09 | What is the daily alert burden? | windows over aggregates |
| 10 | Is sleep lower on away-game days? | within-athlete aggregation |
| 11 | What is a normal load per day type? | quantiles |
| 12 | Does game output differ by status? | weighted average |
| 13 | Who is off baseline in several domains? | UNION ALL stacking |
| 14 | Are any athlete-days missing? | cross join, anti-join |
