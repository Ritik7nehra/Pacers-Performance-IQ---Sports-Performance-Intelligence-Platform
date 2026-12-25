-- Question: How is weekly external load split across position groups?
-- Techniques: conditional aggregation as a pivot
select
    date_trunc('week', r.date) as week_start,
    round(avg(r.external_load_au) filter (where a.position_group = 'Guard'), 1) as guard_mean_au,
    round(avg(r.external_load_au) filter (where a.position_group = 'Wing'), 1) as wing_mean_au,
    round(avg(r.external_load_au) filter (where a.position_group = 'Big'), 1) as big_mean_au
from marts.fct_daily_readiness as r
inner join marts.dim_athlete as a using (athlete_id)
group by week_start
order by week_start;
