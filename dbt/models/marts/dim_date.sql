with calendar as (
    select distinct date from {{ ref('stg_sessions') }}
)

select
    c.date,
    year(c.date) as year,
    month(c.date) as month,
    monthname(c.date) as month_name,
    week(c.date) as iso_week,
    isodow(c.date) as day_of_week,
    dayname(c.date) as day_name,
    g.game_id is not null as is_game_day,
    g.location as game_location
from calendar as c
left join {{ ref('stg_games') }} as g using (date)
