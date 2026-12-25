-- The movement model and the pandas summary are written independently.
with python as (
    select
        cast(date as date) as date,
        athlete_id,
        movement_type,
        camera_view,
        cast(movement_quality_score as double) as movement_quality_score,
        cast(landing_asymmetry_pct as double) as landing_asymmetry_pct,
        movement_flag
    from {{ source('python', 'movement_session_summary') }}
)

select
    coalesce(s.date, p.date) as date,
    coalesce(s.athlete_id, p.athlete_id) as athlete_id,
    s.movement_flag as sql_flag,
    p.movement_flag as python_flag
from {{ ref('fct_movement_session') }} as s
full outer join python as p using (date, athlete_id, movement_type, camera_view)
where
    s.movement_quality_score is null
    or p.movement_quality_score is null
    or abs(s.movement_quality_score - p.movement_quality_score) > 1e-6
    or abs(s.landing_asymmetry_pct - p.landing_asymmetry_pct) > 1e-6
    or s.movement_flag is distinct from p.movement_flag
