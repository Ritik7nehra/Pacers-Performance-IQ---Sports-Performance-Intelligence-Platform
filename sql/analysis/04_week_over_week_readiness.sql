-- Question: How did each athlete's weekly average readiness move?
-- Techniques: DATE_TRUNC, aggregation, LAG
with weekly as (
    select
        athlete_id,
        date_trunc('week', date) as week_start,
        avg(readiness_score) as mean_score,
        count(readiness_score) as scored_days
    from marts.fct_daily_readiness
    group by athlete_id, week_start
)

select
    athlete_id,
    week_start,
    round(mean_score, 1) as mean_score,
    round(mean_score - lag(mean_score) over (partition by athlete_id order by week_start), 1) as change_vs_prior_week,
    scored_days
from weekly
where scored_days >= 4
order by week_start desc, change_vs_prior_week;
