select
    movement_trial_id,
    cast(date as date) as date,
    athlete_id,
    movement_type,
    camera_view,
    cast(trial_number as integer) as trial_number,
    cast(knee_flexion_left_deg as double) as knee_flexion_left_deg,
    cast(knee_flexion_right_deg as double) as knee_flexion_right_deg,
    cast(hip_flexion_left_deg as double) as hip_flexion_left_deg,
    cast(hip_flexion_right_deg as double) as hip_flexion_right_deg,
    cast(trunk_lean_deg as double) as trunk_lean_deg,
    cast(knee_separation_ratio as double) as knee_separation_ratio,
    cast(landing_asymmetry_pct as double) as landing_asymmetry_pct,
    cast(contact_time_ms as double) as contact_time_ms,
    cast(movement_quality_score as double) as movement_quality_score,
    cast(pose_confidence as double) as pose_confidence
from {{ source('clean', 'movement_trials') }}
