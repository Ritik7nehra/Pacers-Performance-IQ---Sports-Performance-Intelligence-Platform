-- Question: Who is off baseline in two or more independent domains today?
-- Techniques: UNPIVOT-style stacking with UNION ALL, then re-aggregation
with today as (
    select * from marts.fct_daily_readiness
    where date = (select max(date) from marts.fct_daily_readiness)
),

domains as (
    select athlete_id, 'sleep' as domain from today where sleep_z <= -1
    union all
    select athlete_id, 'fatigue' from today where fatigue_z >= 1
    union all
    select athlete_id, 'soreness' from today where soreness_z >= 1
    union all
    select athlete_id, 'neuromuscular' from today where cmj_z <= -1 or rsi_z <= -1
    union all
    select athlete_id, 'load' from today where load_z >= 1.5
)

select
    athlete_id,
    count(*) as deviating_domains,
    string_agg(domain, ', ' order by domain) as domains
from domains
group by athlete_id
having count(*) >= 2
order by deviating_domains desc, athlete_id;
