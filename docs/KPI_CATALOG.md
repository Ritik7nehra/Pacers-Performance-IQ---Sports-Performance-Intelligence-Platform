# KPI catalog

One definition per number. All data is synthetic, so no value here says anything about a real athlete or team.

- **Where** names a column. `marts.…` is in `warehouse.duckdb` (dbt); a name without it is in `warehouse.sqlite`.
  A test fails if a column named here does not exist.
- **SQL** is the number of a file in [`sql/analysis/`](../sql/analysis/).
- Headline numbers shared by the dashboard and reports are computed in `src/reporting/kpis.py`; the Power BI
  measures are generated from `src/reporting/powerbi_model.py`.
- Thresholds and windows are set in [`config/settings.yaml`](../config/settings.yaml). Table grains are in the
  [data model](DATA_MODEL.md).
- Days where an athlete is still *Building baseline* are left out of scores and rates.

## Athlete readiness

| KPI | Definition | Where | SQL | Use it for | Not for |
|---|---|---|---|---|---|
| Readiness score | 100 minus a weighted penalty for one-sided deviation from the athlete's own earlier mornings | `marts.fct_daily_readiness.readiness_score` | 01 | Choosing who to talk to | Clearance or injury prediction |
| Discuss / Monitor | Status from the score: Normal at 80 or more, Monitor at 69 or more, otherwise Discuss | `marts.fct_daily_readiness.readiness_status` | 01, 02 | The morning check-in list | A medical label |
| Team mean score | Mean score of scored athletes that morning | `mart_team_daily.mean_readiness_score` | — | Spotting a team-wide shift | Ranking athletes |
| Alert rate (flag rate) | Monitor + Discuss athlete-days ÷ scored athlete-days | `marts.fct_daily_readiness.readiness_status` | 09 | Watching staff workload | Measuring team health |
| Alert rate change | Last 7 days minus the 7 days before, in points | `mart_daily_status.readiness_status` | — | Noticing a trend | Naming a cause |
| Data confidence | High: survey complete and a jump test in the last 3 days. Medium: survey complete and a jump test in the last 7. Otherwise Low | `marts.fct_daily_readiness.data_confidence` | 01 | Judging how far to trust one score | Judging the athlete |
| Surveys in | Share of athletes with a complete survey that morning | `mart_team_daily.wellness_completion_pct` | 07 | Judging how far to trust the board | Judging athletes |

## Workload

| KPI | Definition | Where | SQL | Use it for | Not for |
|---|---|---|---|---|---|
| External load | Simulated tracking-device load, in arbitrary units | `marts.fct_daily_readiness.external_load_au` | 11 | Describing a normal day | Comparing devices or teams |
| Session RPE load | Minutes × rating of perceived exertion | `mart_daily_status.srpe_load_au` | — | Effort as the athlete felt it | Adding it to device load |
| 7-day load | Sum of external load over the previous 7 days, today excluded | `marts.fct_daily_readiness.load_7d_sum` | 06 | Recent volume | Setting playing minutes |
| Acute to chronic ratio | 7-day mean load ÷ 28-day mean load, previous days only | `marts.fct_daily_readiness.exposure_ratio_7d_to_28d` | 03 | Spotting unusual recent load | Injury risk: the ratio is disputed for that |

The readiness score and the ratios use external load.

## Testing

| KPI | Definition | Where | SQL | Use it for | Not for |
|---|---|---|---|---|---|
| Session mean | Mean of the trials of one test on one day | `marts.fct_test_session.session_mean` | 08 | Following one athlete | Comparing protocols |
| Within-session CV | Standard deviation of the trials ÷ their mean | `marts.fct_test_session.session_cv_pct` | — | Trial consistency | Reliability between days |
| Change from baseline | Difference from the athlete's recent sessions, signed so positive is better | `mart_test_change.performance_change_pct` | — | Size of a change | Reading a small change as real |
| Real change rate | Results outside the athlete's prediction interval ÷ evaluated results | `mart_test_change.exceeds_threshold` | — | Checking the rule: about 10% with nothing happening | Praising or flagging a test type |
| Jump percentile in position | Rank of jump height within the position group | `marts.fct_test_session.session_mean` | 05 | Context | Ranking across positions |

## Movement (simulated values)

| KPI | Definition | Where | SQL | Use it for | Not for |
|---|---|---|---|---|---|
| Screening score | 100 minus penalties for knee asymmetry, trunk lean, knee separation and depth | `marts.fct_movement_session.movement_quality_score` | 16 | A prompt to review | Diagnosis or injury risk |
| Landing asymmetry | Left–right knee flexion difference ÷ the larger side | `marts.fct_movement_session.landing_asymmetry_pct` | 15 | Change against own screens | A single-trial judgement |
| Change from own screens | Today's score minus the mean of the athlete's earlier screens | `marts.fct_movement_session.change_from_own_mean` | — | Personal context | Small differences: video error is not modelled |
| Pose confidence | Mean tracking confidence; below 0.80 the screen is marked for review | `marts.fct_movement_session.pose_confidence` | — | Deciding whether to trust a screen | Judging the athlete |

The simulated landings almost never trigger a penalty, so every screen in this data set is *Within recent pattern*.
The flag logic is built and matched against pandas, but this data does not exercise it.

## Game performance

| KPI | Definition | Where | SQL | Use it for | Not for |
|---|---|---|---|---|---|
| Performance index per 36 | (points + 1.5 assists + 1.2 rebounds + 2 deflections − 2 turnovers) ÷ minutes × 36 | `marts.fct_player_game.performance_index_per36` | 12 | Description | Causal claims or player value |
| Effective FG% | Simulated shooting efficiency | `marts.fct_player_game.efg_pct` | 12 | Description | Shot-level analysis: no attempts exist |
| Recent form | Mean index of the last five games minus the season mean | `marts.fct_player_game.performance_index_per36` | 19 | A conversation starter | Small samples |
| Team points, 5-game average | Rolling mean of team points | `marts.mart_game_team.points` | 17 | Showing a trend | Realistic scoring: team minutes exceed 240 |
| Assist to turnover | Team assists ÷ team turnovers | `marts.mart_game_team.assist_to_turnover` | — | Ball security within this season | Comparing with real teams |
| Rest days | Days without a game before this one | `marts.dim_game.rest_days` | 18 | Grouping games | Cause and effect |

Games use the readiness known **that morning**. Player comparisons count games of 10 minutes or more.

## Data quality

| KPI | Definition | Where | Use it for | Not for |
|---|---|---|---|---|
| Rows rejected | Source rows removed, each with a reason | `data/quality/cleaning_summary.csv` | Checking a load | Estimating how often real feeds fail |
| Values corrected | Values standardised, each logged with before and after | `data/quality/corrections.csv` | Tracing a change | Same |
| Athlete-days with no record | Days between the first and last record with no session or survey | `data/quality/cleaning_summary.csv` | Finding gaps | Assuming the athlete rested |
| Duplicate keys | Checks on the clean tables, expected to be zero | `audit_data_quality.duplicate_key_rows` | Guarding the load | Proving values are right |

## Alert quality (simulation only)

Measured against days the simulator deliberately disrupted, on seasons not used to set thresholds. Results are in
[`reports/alert_quality/method_comparison.csv`](../reports/alert_quality/method_comparison.csv).

| KPI | Definition | Use it for | Not for |
|---|---|---|---|
| Disrupted days caught (recall) | Disrupted days that were flagged ÷ disrupted days | Comparing scoring designs | Any claim about real athletes |
| Flags that were right (precision) | Flags on a disrupted day ÷ all flags | Setting expectations with staff | Same |
| False flags per athlete-week | Flags on undisrupted days, per athlete per 7 days | Choosing an alert budget | Same |
| Average precision | How well the score ranks disrupted days above the rest | Comparing methods at any budget | Same |
