-- The same result, reading each athlete's rows once in date order.
select
    athlete_id,
    date,
    sum(external_load_au) over (
        partition by athlete_id
        order by julianday(date)
        range between 28 preceding and 1 preceding
    ) as load_prior_28d
from session_load
order by athlete_id, date;
