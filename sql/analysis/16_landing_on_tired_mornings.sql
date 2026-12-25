-- Question: Do athletes land differently on mornings they report more fatigue than usual? (association only)
-- Techniques: per-athlete median in a CTE, join back, conditional aggregation
with usual as (
    select athlete_id, median(fatigue) as usual_fatigue
    from marts.fct_movement_session
    group by athlete_id
),

screens as (
    select
        m.athlete_id,
        case when m.fatigue > u.usual_fatigue then 'More tired than usual' else 'Usual or less' end as morning,
        (m.knee_flexion_left_deg + m.knee_flexion_right_deg) / 2 as knee_flexion_deg,
        m.trunk_lean_deg,
        m.movement_quality_score
    from marts.fct_movement_session as m
    inner join usual as u using (athlete_id)
    where m.fatigue is not null
)

select
    morning,
    count(*) as screens,
    count(distinct athlete_id) as athletes,
    round(avg(knee_flexion_deg), 1) as mean_knee_flexion_deg,
    round(avg(trunk_lean_deg), 1) as mean_trunk_lean_deg,
    round(avg(movement_quality_score), 2) as mean_screening_score
from screens
group by morning
order by morning;
