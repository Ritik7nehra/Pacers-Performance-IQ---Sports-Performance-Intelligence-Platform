-- One row per scheduled game, with how much rest the team had before it.
select
    game_id,
    date,
    opponent_code,
    location,
    game_number,
    date - lag(date) over (order by date) - 1 as rest_days
from {{ ref('stg_games') }}
