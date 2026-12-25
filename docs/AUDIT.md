# Audit of version 1

Version 1 ran and its tests passed. These problems did not show up as errors, which is why they are worth writing
down. Figures are from the seed-42 season unless stated.

| # | Finding | Evidence | Fix | What stops it coming back |
|---|---|---|---|---|
| 1 | The project was published as a single zip file | GitHub showed a README and an archive; no code could be read | Source unpacked into the repository | n/a |
| 2 | **Look-ahead leakage:** morning readiness used the same day's training load, so a "pre-game" score contained the game | Load was more than 1 SD high on 49% of game-day rows against 10% of others; after the fix, 12% on game days | Load features stop at D-1 | `tests/test_timing.py`, dbt test `assert_load_uses_only_prior_days` |
| 3 | **Pseudo-replication:** a jump test carried forward for a week entered the baseline each day | 840 real tests became 2,925 baseline observations; jump z-scores beyond 2 SD were 15.5% against 10.5% after the fix | Baselines use test days only | `test_jump_baseline_counts_each_test_once` |
| 4 | Sprint, change-of-direction and strength changes were never evaluated | All 420 results read "Building baseline": a 28-day window never held enough monthly tests | Baseline is the last 8 sessions | `test_every_test_type_can_build_a_baseline` |
| 5 | The jump change rule was mostly noise | 56% of evaluable sessions were called a meaningful change | 90% prediction interval | `test_change_rule_fires_rarely` |
| 6 | The SQL schema file was never applied | Tables were created by pandas with no primary or foreign keys | Schema applied first; load fails on violations and keeps the old database | `test_warehouse_enforces_keys`, `test_failed_load_keeps_the_previous_warehouse` |
| 7 | The README pointed to files that did not exist | Three missing documents, three missing test files, a local `file:///D:/` link and a wrong clone URL | README rewritten | n/a |
| 8 | Dashboard charts used two y-axes and mixed units on one axis | Apparent correlations depended on axis scaling | One axis per chart; small multiples | Chart helpers in `src/reporting/plots.py` |

## Effect on the alert list

Findings 2 and 3 are the ones that change who staff talk to. Measured on 40 held-out simulated seasons, average
precision rose from 0.16 to 0.23 with the load fix and to 0.29 with both. See
[`reports/alert_quality/method_comparison.csv`](../reports/alert_quality/method_comparison.csv).

## Open questions that data alone cannot settle

These change what staff see, so they are left as settings and recommendations:

- Should load move the score at all, or only be shown beside it? Removing it raises recall at a 10% budget from
  65% to 71% on simulated disruptions, which are wellness events by construction.
- How long should a jump test keep moving the score? Seven days today (`test_signal_max_age_days`). Test-day only
  scores 73% recall, but real neuromuscular fatigue can outlast a day.
- Load also explains the mornings when most of the roster is flagged at once. In the seed-42 season five mornings
  flag 8 to 12 of 15 athletes, each after unusually heavy team load; with the load factor left out, none of those
  five flags more than 3.
