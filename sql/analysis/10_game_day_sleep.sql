-- Question: Do athletes report less sleep on away-game days? (descriptive)
-- Techniques: CASE bucketing, within-athlete difference before averaging
with per_athlete as (
    select
        r.athlete_id,
        case
            when d.game_location = 'Away' then 'Away game day'
            when d.game_location = 'Home' then 'Home game day'
            else 'No game'
        end as day_context,
        avg(r.sleep_hours) as mean_sleep
    from marts.fct_daily_readiness as r
    inner join marts.dim_date as d using (date)
    group by r.athlete_id, day_context
)

select
    day_context,
    count(*) as athletes,
    round(avg(mean_sleep), 2) as mean_sleep_hours,
    round(min(mean_sleep), 2) as lowest_athlete_mean,
    round(max(mean_sleep), 2) as highest_athlete_mean
from per_athlete
group by day_context
order by mean_sleep_hours;
