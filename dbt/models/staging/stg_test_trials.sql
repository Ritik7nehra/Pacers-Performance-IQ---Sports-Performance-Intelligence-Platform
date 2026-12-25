select
    test_session_id,
    cast(date as date) as date,
    athlete_id,
    test_name,
    metric_name,
    cast(trial_number as integer) as trial_number,
    side,
    cast(value as double) as value,
    unit
from {{ source('clean', 'testing_long') }}
