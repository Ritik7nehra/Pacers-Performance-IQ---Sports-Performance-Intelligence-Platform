select
    game_id,
    cast(date as date) as date,
    opponent_code,
    location,
    cast(game_number as integer) as game_number
from {{ source('clean', 'schedule') }}
