-- The team mart must add up to the player rows, and cover every scheduled game.
with players as (
    select game_id, sum(points) as points, sum(turnovers) as turnovers
    from {{ ref('fct_player_game') }}
    group by game_id
)

select d.game_id, t.points as team_points, p.points as player_points
from {{ ref('dim_game') }} as d
left join {{ ref('mart_game_team') }} as t using (game_id)
left join players as p using (game_id)
where
    t.game_id is null
    or abs(t.points - p.points) > 1e-6
    or abs(t.turnovers - p.turnovers) > 1e-6
