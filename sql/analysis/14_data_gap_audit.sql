-- Question: Does any athlete have a calendar day with no record at all?
-- Techniques: cross join to build the expected grid, left join, then count what is missing
with expected as (
    select a.athlete_id, d.date
    from marts.dim_athlete as a
    cross join marts.dim_date as d
)

select
    e.athlete_id,
    count(*) as expected_days,
    count(r.date) as recorded_days,
    count(*) - count(r.date) as missing_days
from expected as e
left join marts.fct_daily_readiness as r using (athlete_id, date)
group by e.athlete_id
order by missing_days desc, e.athlete_id;
