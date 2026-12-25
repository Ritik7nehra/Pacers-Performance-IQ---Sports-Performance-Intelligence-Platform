-- Question: What does a normal load look like for each type of day?
-- Techniques: quantiles with QUANTILE_CONT
select
    session_type,
    count(*) as athlete_days,
    round(quantile_cont(external_load_au, 0.25), 1) as p25_au,
    round(median(external_load_au), 1) as median_au,
    round(quantile_cont(external_load_au, 0.75), 1) as p75_au,
    round(quantile_cont(external_load_au, 0.95), 1) as p95_au
from marts.fct_daily_readiness
group by session_type
order by median_au desc;
