select
    date,
    count(distinct athlete_id) as athletes_reporting,
    avg(readiness_score) as mean_readiness_score,
    sum(external_load_au) as total_external_load_au,
    avg(survey_complete) * 100 as wellness_completion_pct,
    count(*) filter (where readiness_status = 'Normal') as normal_count,
    count(*) filter (where readiness_status = 'Monitor') as monitor_count,
    count(*) filter (where readiness_status = 'Discuss') as discuss_count,
    count(*) filter (where readiness_status = 'Building baseline') as building_baseline_count
from {{ ref('fct_daily_readiness') }}
group by date
