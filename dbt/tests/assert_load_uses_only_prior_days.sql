-- Look-ahead guard: the 7-day load on day D must equal the sum of days D-7..D-1.
with expected as (
    select
        f.date,
        f.athlete_id,
        sum(s.external_load_au) as load_from_prior_days
    from {{ ref('fct_daily_readiness') }} as f
    inner join {{ ref('stg_sessions') }} as s
        on s.athlete_id = f.athlete_id
        and s.date between f.date - interval 7 day and f.date - interval 1 day
    group by f.date, f.athlete_id
)

select f.date, f.athlete_id, f.load_7d_sum, e.load_from_prior_days
from {{ ref('fct_daily_readiness') }} as f
inner join expected as e using (date, athlete_id)
where abs(f.load_7d_sum - e.load_from_prior_days) > 1e-6
