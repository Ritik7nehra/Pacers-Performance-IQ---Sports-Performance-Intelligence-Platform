-- One row per athlete and screening day. The screening values are simulated; the
-- flag is a prompt to look, not a diagnosis.
with screens as (
    select
        *,
        avg(movement_quality_score) over earlier as prior_mean_score,
        count(*) over earlier as prior_screens,
        lag(movement_quality_score) over (
            partition by athlete_id, movement_type, camera_view order by date
        ) as previous_score
    from {{ ref('int_movement_sessions') }}
    window earlier as (
        partition by athlete_id, movement_type, camera_view
        order by date rows between unbounded preceding and 1 preceding
    )
)

select
    s.*,
    s.movement_quality_score - s.previous_score as change_from_previous,
    s.movement_quality_score - s.prior_mean_score as change_from_own_mean,
    case
        when s.pose_confidence < {{ var('movement_minimum_pose_confidence') }} then 'Low confidence - review video'
        when s.movement_quality_score < {{ var('movement_discuss_below') }} then 'Discuss movement trial'
        when s.movement_quality_score < {{ var('movement_monitor_below') }} then 'Monitor movement trial'
        else 'Within recent pattern'
    end as movement_flag,
    r.readiness_status,
    r.fatigue
from screens as s
left join {{ ref('fct_daily_readiness') }} as r using (date, athlete_id)
