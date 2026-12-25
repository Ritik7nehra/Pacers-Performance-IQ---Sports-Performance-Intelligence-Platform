-- Same player-games, and the same pre-game readiness on each, as the pandas join.
with python as (
    select
        game_id,
        athlete_id,
        try_cast(minutes as double) as minutes,
        try_cast(readiness_score as double) as readiness_score
    from {{ source('python', 'game_readiness') }}
)

select
    coalesce(s.game_id, p.game_id) as game_id,
    coalesce(s.athlete_id, p.athlete_id) as athlete_id,
    s.readiness_score as sql_score,
    p.readiness_score as python_score
from {{ ref('fct_player_game') }} as s
full outer join python as p using (game_id, athlete_id)
where
    s.minutes is null
    or p.minutes is null
    or abs(s.minutes - p.minutes) > 1e-6
    or (s.readiness_score is null) != (p.readiness_score is null)
    or abs(s.readiness_score - p.readiness_score) > 1e-6
