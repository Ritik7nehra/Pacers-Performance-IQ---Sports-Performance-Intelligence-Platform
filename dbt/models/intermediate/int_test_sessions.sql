-- One row per athlete, test session and metric, summarising repeated trials.
select
    test_session_id,
    date,
    athlete_id,
    test_name,
    metric_name,
    side,
    unit,
    avg(value) as session_mean,
    stddev_samp(value) as session_sd,
    count(*) as trial_count,
    case
        when count(*) >= 2 and abs(avg(value)) > 1e-12 then stddev_samp(value) / abs(avg(value)) * 100
    end as session_cv_pct
from {{ ref('stg_test_trials') }}
group by all
