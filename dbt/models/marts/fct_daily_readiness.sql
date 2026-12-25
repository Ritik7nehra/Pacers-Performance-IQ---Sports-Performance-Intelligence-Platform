-- The explainable readiness score, implemented in SQL. It must agree with the
-- Python pipeline row for row (tests/assert_matches_python_pipeline.sql).
with concerns as (
    select
        *,
        case when sleep_z is not null then least(greatest(-sleep_z, 0), {{ var('robust_z_cap') }}) end as c_sleep,
        case when fatigue_z is not null then least(greatest(fatigue_z, 0), {{ var('robust_z_cap') }}) end as c_fatigue,
        case when soreness_z is not null then least(greatest(soreness_z, 0), {{ var('robust_z_cap') }}) end as c_soreness,
        case when cmj_z is not null then least(greatest(-cmj_z, 0), {{ var('robust_z_cap') }}) end as c_cmj,
        case when rsi_z is not null then least(greatest(-rsi_z, 0), {{ var('robust_z_cap') }}) end as c_rsi,
        case when load_z is not null then least(greatest(load_z - 0.5, 0), {{ var('robust_z_cap') }}) end as c_load
    from {{ ref('int_daily_features') }}
),

weighted as (
    select
        *,
        coalesce({{ var('weight_sleep') }} * c_sleep, 0) as w_sleep,
        coalesce({{ var('weight_fatigue') }} * c_fatigue, 0) as w_fatigue,
        coalesce({{ var('weight_soreness') }} * c_soreness, 0) as w_soreness,
        coalesce({{ var('weight_cmj') }} * c_cmj, 0) as w_cmj,
        coalesce({{ var('weight_rsi') }} * c_rsi, 0) as w_rsi,
        coalesce({{ var('weight_load') }} * c_load, 0) as w_load
    from concerns
),

scored as (
    select
        *,
        w_sleep + w_fatigue + w_soreness + w_cmj + w_rsi + w_load as weighted_penalty,
        greatest(w_sleep, w_fatigue, w_soreness, w_cmj, w_rsi, w_load) as largest_contribution,
        baseline_observations >= {{ var('minimum_baseline_observations') }} as has_baseline
    from weighted
),

final as (
    select
        *,
        case when has_baseline
            then least(greatest(100 - {{ var('points_per_unit') }} * weighted_penalty, 0), 100)
        end as readiness_score
    from scored
)

select
    date,
    athlete_id,
    session_type,
    external_load_au,
    prior_load_au,
    load_7d_sum,
    load_7d_mean,
    load_28d_mean,
    exposure_ratio_7d_to_28d,
    sleep_hours,
    fatigue,
    soreness,
    survey_complete,
    jump_height_cm,
    rsi_mod,
    cmj_test_date,
    days_since_cmj,
    baseline_observations,
    load_z,
    sleep_z,
    fatigue_z,
    soreness_z,
    cmj_z,
    rsi_z,
    case when has_baseline then weighted_penalty end as weighted_penalty,
    readiness_score,
    case
        when not has_baseline then 'Building baseline'
        when readiness_score >= {{ var('normal_threshold') }} then 'Normal'
        when readiness_score >= {{ var('monitor_threshold') }} then 'Monitor'
        else 'Discuss'
    end as readiness_status,
    case
        when not has_baseline then 'Insufficient individual history'
        when largest_contribution <= 0 then 'No material deviation'
        when w_sleep = largest_contribution then 'Sleep below personal baseline'
        when w_fatigue = largest_contribution then 'Fatigue above personal baseline'
        when w_soreness = largest_contribution then 'Soreness above personal baseline'
        when w_cmj = largest_contribution then 'CMJ height below personal baseline'
        when w_rsi = largest_contribution then 'RSI-mod below personal baseline'
        else 'External load above personal baseline'
    end as top_contributing_factor,
    case
        when survey_complete = 1 and days_since_cmj between 0 and 3 then 'High'
        when survey_complete = 1 and days_since_cmj between 0 and {{ var('test_forward_fill_days') }} then 'Medium'
        else 'Low'
    end as data_confidence
from final
