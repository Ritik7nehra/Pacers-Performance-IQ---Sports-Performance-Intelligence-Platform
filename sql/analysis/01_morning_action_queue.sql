-- Question: Who should performance staff talk to this morning, and why?
-- Techniques: scalar subquery, CASE ordering
select
    r.athlete_id,
    a.display_name,
    a.position_group,
    round(r.readiness_score, 1) as readiness_score,
    r.readiness_status,
    r.top_contributing_factor,
    r.data_confidence
from marts.fct_daily_readiness as r
inner join marts.dim_athlete as a using (athlete_id)
where r.date = (select max(date) from marts.fct_daily_readiness)
order by
    case r.readiness_status when 'Discuss' then 1 when 'Monitor' then 2 else 3 end,
    r.readiness_score;
