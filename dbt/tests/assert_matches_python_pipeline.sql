-- The SQL model and the pandas pipeline are written independently. Any row where
-- they disagree is a bug in one of them.
with python as (
    select
        cast(date as date) as date,
        athlete_id,
        try_cast(readiness_score as double) as readiness_score,
        readiness_status,
        top_contributing_factor,
        data_confidence,
        try_cast(sleep_z as double) as sleep_z,
        try_cast(cmj_z as double) as cmj_z,
        try_cast(load_z as double) as load_z
    from {{ source('python', 'daily_status') }}
)

select
    coalesce(s.date, p.date) as date,
    coalesce(s.athlete_id, p.athlete_id) as athlete_id,
    s.readiness_score as sql_score,
    p.readiness_score as python_score,
    s.readiness_status as sql_status,
    p.readiness_status as python_status
from {{ ref('fct_daily_readiness') }} as s
full outer join python as p using (date, athlete_id)
where
    s.athlete_id is null
    or p.athlete_id is null
    or s.readiness_status is distinct from p.readiness_status
    or s.top_contributing_factor is distinct from p.top_contributing_factor
    or s.data_confidence is distinct from p.data_confidence
    or (s.readiness_score is null) != (p.readiness_score is null)
    or abs(s.readiness_score - p.readiness_score) > 1e-6
    or (s.sleep_z is null) != (p.sleep_z is null)
    or abs(s.sleep_z - p.sleep_z) > 1e-6
    or (s.cmj_z is null) != (p.cmj_z is null)
    or abs(s.cmj_z - p.cmj_z) > 1e-6
    or (s.load_z is null) != (p.load_z is null)
    or abs(s.load_z - p.load_z) > 1e-6
