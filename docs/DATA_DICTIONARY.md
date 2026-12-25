# Data dictionary

All athlete-monitoring fields in this repository are synthetic.

## Source files (`data/raw/`)

One CSV per source, named like the clean table it becomes, plus `sessions_late.csv` (rows that arrived after the
main export). Columns match the warehouse tables below. `wellness.csv` also has `submitted_at`, used to keep the
latest submission; it is dropped from the clean table. `testing_long.csv` may report `_cm` metrics in inches or
metres, named in `unit`. The files contain problems added on purpose: see [data flow](DATA_FLOW.md).

## Quality records (`data/quality/`)

| File | Contents |
|---|---|
| `rejected_rows.csv` | `source`, `file`, `line` (1 is the header), `reason`, `record` (the original row as JSON) |
| `corrections.csv` | `source`, `file`, `line`, `column`, `rule`, `before`, `after` |
| `cleaning_summary.csv` | Per source: rows received, rejected and clean; late rows merged; values corrected or set to missing; athlete-days with no record |
| `run_manifest.json` | SHA-256 of every input and output of the last run |
| `run_history.csv` | The summary of every run on this machine, with its time and output hashes |

## `dim_athlete`

| Field | Meaning |
|---|---|
| `athlete_id` | De-identified synthetic key |
| `display_name` | Synthetic label used in dashboards |
| `position_group` | Guard, Wing, or Big |
| `role_tier` | Core, Rotation, or Development demonstration group |
| `dominant_side` | Synthetic preferred side |
| `height_cm`, `mass_kg` | Synthetic anthropometrics |
| `data_classification` | Explicit synthetic/de-identified label |

## `fact_session`

| Field | Meaning |
|---|---|
| `session_type` | Game, Practice, Strength, Recovery, Shootaround, or Off |
| `session_minutes` | Exposure duration |
| `session_rpe` | Demonstration session RPE from 0–10 |
| `srpe_load_au` | Session minutes × session RPE |
| `external_load_au` | Synthetic tracking-derived external-load index |
| `high_accel_count`, `high_decel_count` | Synthetic high-intensity event counts |
| `jump_count` | Synthetic jump exposure |
| `high_speed_distance_m` | Synthetic high-speed distance |

## `fact_wellness`

| Field | Meaning |
|---|---|
| `sleep_hours` | Self-reported sleep duration |
| `sleep_quality_1_10` | Self-reported sleep quality |
| `fatigue_1_10` | Higher means more fatigue |
| `soreness_1_10` | Higher means more soreness |
| `stress_1_10` | Higher means more stress |
| `mood_1_10` | Higher means more positive mood |
| `survey_complete` | Completion indicator |

## `fact_test_trial`

Long-format repeated trials.

| Field | Meaning |
|---|---|
| `test_session_id` | Athlete-date-test-side key |
| `test_name` | CMJ, Sprint10m, COD505, or IMTP |
| `metric_name` | Metric identifier |
| `trial_number` | Repeated trial number |
| `side` | Bilateral, Left, or Right |
| `value`, `unit` | Recorded synthetic result |
| `device` | Demonstration source device |

## `fact_movement_trial`

All values are simulated; none were measured from video.

| Field | Meaning |
|---|---|
| `knee_flexion_left_deg`, `knee_flexion_right_deg` | 2D knee joint angles at representative frame |
| `hip_flexion_left_deg`, `hip_flexion_right_deg` | 2D hip joint angles |
| `trunk_lean_deg` | Trunk angle from image vertical |
| `knee_separation_ratio` | Frontal knee width divided by ankle width |
| `landing_asymmetry_pct` | Absolute left/right knee-angle difference relative to larger side |
| `contact_time_ms` | Synthetic contact-time feature in demo data |
| `movement_quality_score` | Transparent, non-clinical heuristic score |
| `pose_confidence` | Mean model visibility/confidence for selected landmarks |
| `clinical_use` | Explicit screening-only label |

## `fact_game_performance`

One row per athlete per game: `minutes`, `points`, `assists`, `rebounds`, `turnovers`, `deflections`, `efg_pct`,
`usage_rate`, `estimated_possessions`, `performance_index_per36`.

## `dim_game` and `dim_date`

`dim_game`: `game_id`, `date`, `opponent_code`, `location`, `game_number`. `dim_date`: calendar attributes and
`is_game_day`.

## `mart_daily_status`

One row per athlete per day, describing the morning of that day.

| Field | Meaning |
|---|---|
| `load_prior_day_au` | Yesterday's external load |
| `load_7d_sum`, `load_7d_mean`, `load_28d_mean` | Rolling load ending yesterday |
| `exposure_ratio_7d_to_28d` | Descriptive recent-to-longer load ratio; not an injury-risk probability |
| `load_z`, `sleep_z`, `fatigue_z`, `soreness_z` | Robust deviation from the previous 28 days |
| `cmj_z`, `rsi_z` | Robust deviation from the previous 12 test days; blank when the test has expired |
| `cmj_test_date`, `days_since_cmj` | Which jump test is showing and how old it is |
| `baseline_observations` | Earlier complete surveys |
| `readiness_score` | 0-100 communication aid; blank while building a baseline |
| `readiness_status` | Normal, Monitor, Discuss or Building baseline |
| `top_contributing_factor` | Largest weighted concern |
| `weighted_penalty` | Weighted concern before conversion to points |
| `data_confidence` | High, Medium or Low, from survey completeness and test age |
| `action_note` | Suggested next step for staff |

## `mart_test_change`

| Field | Meaning |
|---|---|
| `session_mean`, `session_sd`, `trial_count`, `session_cv_pct` | This session's trials |
| `baseline_observations` | Earlier sessions used, up to 8 |
| `baseline_mean`, `baseline_sd` | Mean and SD of those session means |
| `typical_error_estimate` | Median within-session SD of those sessions |
| `smallest_worthwhile_change` | 0.2 × baseline SD |
| `signal_threshold` | Distance from baseline needed to count (90% prediction interval) |
| `raw_change`, `raw_change_pct` | Signed difference from baseline |
| `performance_change_pct` | Same, with the sign set so positive is better |
| `change_signal` | Improved, Stable, Declined or Building baseline |
| `exceeds_threshold` | 1 when improved or declined |

## Other marts

`mart_team_daily` (team roll-up per day), `mart_test_session`, `mart_test_reliability` (within-session CV by
position), `mart_movement_session`, `mart_game_readiness` (each game joined to that morning's readiness),
`audit_data_quality` and `meta_data_catalog`.

## dbt marts (`warehouse.duckdb`)

`marts.dim_athlete`, `marts.dim_date`, `marts.dim_game`, `marts.fct_daily_readiness`, `marts.fct_test_session`,
`marts.fct_movement_session`, `marts.fct_player_game`, `marts.mart_team_daily`, `marts.mart_game_team`. Grains
and keys are in the [data model](DATA_MODEL.md); column tests are in `dbt/models/marts/_marts.yml`.

## Simulator answer key (`data/ground_truth/`)

`ground_truth_events.csv`: the athlete-days that were deliberately disrupted, used only to evaluate alerts.
`injected_faults.csv`: the file and line of every problem added to the source files, used only by tests. Neither
is read by cleaning or scoring.
