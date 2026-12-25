-- Question: Which athletes have been flagged several days in a row?
-- Techniques: gaps-and-islands with two ROW_NUMBER sequences
with numbered as (
    select
        athlete_id,
        date,
        readiness_status in ('Monitor', 'Discuss') as flagged,
        row_number() over (partition by athlete_id order by date)
        - row_number() over (
            partition by athlete_id, readiness_status in ('Monitor', 'Discuss') order by date
        ) as island
    from marts.fct_daily_readiness
)

select
    athlete_id,
    min(date) as streak_start,
    max(date) as streak_end,
    count(*) as days_flagged
from numbered
where flagged
group by athlete_id, island
having count(*) >= 3
order by days_flagged desc, streak_start;
