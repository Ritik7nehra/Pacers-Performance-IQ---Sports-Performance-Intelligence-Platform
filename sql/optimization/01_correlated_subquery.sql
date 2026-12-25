-- For every athlete and day: external load over the previous 28 days, today excluded.
-- This version looks the earlier rows up again for every single row.
select
    athlete_id,
    date,
    (
        select sum(p.external_load_au)
        from session_load as p
        where p.athlete_id = s.athlete_id
          and p.date >= date(s.date, '-28 day')
          and p.date < s.date
    ) as load_prior_28d
from session_load as s
order by athlete_id, date;
