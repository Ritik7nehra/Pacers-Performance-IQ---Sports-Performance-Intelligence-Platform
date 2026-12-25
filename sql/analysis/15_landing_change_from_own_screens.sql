-- Question: Whose latest landing screen differs most from their own earlier screens? (simulated values)
-- Techniques: window frame that excludes the current row, QUALIFY for the latest row
with screens as (
    select
        athlete_id,
        movement_type,
        date,
        (knee_flexion_left_deg + knee_flexion_right_deg) / 2 as knee_flexion_deg,
        landing_asymmetry_pct,
        avg((knee_flexion_left_deg + knee_flexion_right_deg) / 2) over earlier as usual_knee_flexion_deg,
        avg(landing_asymmetry_pct) over earlier as usual_asymmetry_pct,
        prior_screens
    from marts.fct_movement_session
    window earlier as (
        partition by athlete_id, movement_type, camera_view
        order by date rows between unbounded preceding and 1 preceding
    )
)

select
    athlete_id,
    movement_type,
    date,
    prior_screens,
    round(knee_flexion_deg - usual_knee_flexion_deg, 1) as knee_flexion_change_deg,
    round(landing_asymmetry_pct - usual_asymmetry_pct, 1) as asymmetry_change_points
from screens
where prior_screens >= 3
qualify row_number() over (partition by athlete_id, movement_type order by date desc) = 1
order by abs(knee_flexion_deg - usual_knee_flexion_deg) desc;
