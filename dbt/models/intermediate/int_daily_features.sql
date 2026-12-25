-- Features as staff would see them on the MORNING of `date`: wellness and tests
-- from that morning, training and game load only up to the previous day.
with days as (
    select
        s.date,
        s.athlete_id,
        s.session_type,
        s.external_load_au,
        lag(s.external_load_au) over (partition by s.athlete_id order by s.date) as prior_load_au,
        w.sleep_hours,
        w.fatigue,
        w.soreness,
        coalesce(w.survey_complete, 0) as survey_complete
    from {{ ref('stg_sessions') }} as s
    left join {{ ref('stg_wellness') }} as w using (date, athlete_id)
),

rolled as (
    select
        *,
        coalesce(sum(survey_complete) over (
            partition by athlete_id order by date rows between unbounded preceding and 1 preceding
        ), 0) as baseline_observations,
        sum(prior_load_au) over (partition by athlete_id order by date rows 6 preceding) as load_7d_sum,
        case when count(prior_load_au) over (partition by athlete_id order by date rows 6 preceding) >= 3
            then avg(prior_load_au) over (partition by athlete_id order by date rows 6 preceding)
        end as load_7d_mean,
        case when count(prior_load_au) over (partition by athlete_id order by date rows 27 preceding) >= 7
            then avg(prior_load_au) over (partition by athlete_id order by date rows 27 preceding)
        end as load_28d_mean,
        {{ robust_z('prior_load_au', var('baseline_window_days'), var('minimum_baseline_observations')) }} as load_z,
        {{ robust_z('sleep_hours', var('baseline_window_days'), var('minimum_baseline_observations')) }} as sleep_z,
        {{ robust_z('fatigue', var('baseline_window_days'), var('minimum_baseline_observations')) }} as fatigue_z,
        {{ robust_z('soreness', var('baseline_window_days'), var('minimum_baseline_observations')) }} as soreness_z
    from days
)

select
    r.*,
    r.load_7d_mean / nullif(r.load_28d_mean, 0) as exposure_ratio_7d_to_28d,
    case when r.date - t.date <= {{ var('test_forward_fill_days') }} then t.date end as cmj_test_date,
    case when r.date - t.date <= {{ var('test_forward_fill_days') }} then r.date - t.date end as days_since_cmj,
    case when r.date - t.date <= {{ var('test_forward_fill_days') }} then t.jump_height_cm end as jump_height_cm,
    case when r.date - t.date <= {{ var('test_forward_fill_days') }} then t.rsi_mod end as rsi_mod,
    case when r.date - t.date <= {{ var('test_signal_max_age_days') }} then t.cmj_z end as cmj_z,
    case when r.date - t.date <= {{ var('test_signal_max_age_days') }} then t.rsi_z end as rsi_z
from rolled as r
asof left join {{ ref('int_cmj_tests') }} as t
    on r.athlete_id = t.athlete_id and r.date >= t.date
