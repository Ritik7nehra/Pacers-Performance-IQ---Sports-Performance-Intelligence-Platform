-- One row per athlete, screening day and movement, averaging the repeated trials.
select
    date,
    athlete_id,
    movement_type,
    camera_view,
    count(*) as trial_count,
    avg(knee_flexion_left_deg) as knee_flexion_left_deg,
    avg(knee_flexion_right_deg) as knee_flexion_right_deg,
    avg(hip_flexion_left_deg) as hip_flexion_left_deg,
    avg(hip_flexion_right_deg) as hip_flexion_right_deg,
    avg(trunk_lean_deg) as trunk_lean_deg,
    avg(knee_separation_ratio) as knee_separation_ratio,
    avg(landing_asymmetry_pct) as landing_asymmetry_pct,
    avg(contact_time_ms) as contact_time_ms,
    avg(movement_quality_score) as movement_quality_score,
    avg(pose_confidence) as pose_confidence
from {{ ref('stg_movement_trials') }}
group by date, athlete_id, movement_type, camera_view
