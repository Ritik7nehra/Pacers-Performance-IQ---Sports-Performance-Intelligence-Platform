-- Question: Whose recent load is furthest from what they are used to?
-- Techniques: latest-row-per-group with QUALIFY, ratio with NULLIF
select
    athlete_id,
    date,
    round(load_7d_mean, 1) as acute_7d_mean_au,
    round(load_28d_mean, 1) as chronic_28d_mean_au,
    round(load_7d_mean / nullif(load_28d_mean, 0), 2) as acute_to_chronic
from marts.fct_daily_readiness
qualify row_number() over (partition by athlete_id order by date desc) = 1
order by abs(load_7d_mean / nullif(load_28d_mean, 0) - 1) desc;
