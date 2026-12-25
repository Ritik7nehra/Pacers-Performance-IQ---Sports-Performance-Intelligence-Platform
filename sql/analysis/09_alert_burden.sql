-- Question: How many conversations does the alert list ask of staff each day?
-- Techniques: two-level aggregation, share of total with a window over aggregates
with per_day as (
    select
        date,
        count(*) filter (where readiness_status in ('Monitor', 'Discuss')) as alerts
    from marts.fct_daily_readiness
    where readiness_status != 'Building baseline'
    group by date
)

select
    alerts as athletes_flagged,
    count(*) as number_of_days,
    round(100.0 * count(*) / sum(count(*)) over (), 1) as pct_of_days,
    round(100.0 * sum(count(*)) over (order by alerts) / sum(count(*)) over (), 1) as cumulative_pct
from per_day
group by alerts
order by alerts;
