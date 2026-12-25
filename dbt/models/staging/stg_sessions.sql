select
    session_id,
    cast(date as date) as date,
    athlete_id,
    session_type,
    cast(session_minutes as double) as session_minutes,
    cast(session_rpe as double) as session_rpe,
    cast(srpe_load_au as double) as srpe_load_au,
    cast(external_load_au as double) as external_load_au,
    cast(jump_count as double) as jump_count,
    cast(high_speed_distance_m as double) as high_speed_distance_m,
    game_id
from {{ source('clean', 'sessions') }}
