# Data dictionary

All athlete-monitoring fields in this repository are synthetic.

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

## `mart_daily_status`

| Field | Meaning |
|---|---|
| `load_7d_sum` | Rolling seven-day external-load sum |
| `load_7d_mean`, `load_28d_mean` | Rolling context values |
| `exposure_ratio_7d_to_28d` | Descriptive recent-to-longer load ratio; not an injury-risk probability |
| `*_z` | Robust deviation from prior 28 observations |
| `baseline_observations` | Number of prior daily records |
| `readiness_score` | Explainable communication score from 0–100 |
| `readiness_status` | Building baseline, Normal, Monitor, or Discuss |
| `top_contributing_factor` | Largest weighted concern component |
| `data_confidence` | High, Medium, or Low based on questionnaire and test recency |
| `action_note` | Human-review workflow, never an automated clearance decision |

## `mart_test_change`

| Field | Meaning |
|---|---|
| `session_mean`, `session_sd`, `session_cv_pct` | Trial summary and within-session variability |
| `baseline_mean_28d`, `baseline_sd_28d` | Prior 28-day test context |
| `typical_error_estimate` | Median recent within-session SD |
| `smallest_worthwhile_change_demo` | 0.2 × recent between-session SD demonstration |
| `signal_threshold` | Larger of typical error and SWC demo |
| `performance_change_pct` | Direction-adjusted change; positive is better |
| `change_signal` | Building baseline, Stable, Improved, or Declined |

## `mart_game_readiness`

Joins game outcomes to same-day monitoring context. It is intended for descriptive exploration and software demonstration only.
