select
    game_id,
    cast(date as date) as date,
    athlete_id,
    opponent_code,
    location,
    cast(minutes as double) as minutes,
    cast(points as double) as points,
    cast(assists as double) as assists,
    cast(rebounds as double) as rebounds,
    cast(turnovers as double) as turnovers,
    cast(deflections as double) as deflections,
    try_cast(efg_pct as double) as efg_pct,
    cast(usage_rate as double) as usage_rate,
    cast(estimated_possessions as double) as estimated_possessions,
    try_cast(performance_index_per36 as double) as performance_index_per36
from {{ source('clean', 'game_performance') }}
