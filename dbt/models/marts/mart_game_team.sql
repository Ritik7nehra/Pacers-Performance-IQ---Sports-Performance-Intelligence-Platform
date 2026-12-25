-- One row per game: team totals and the readiness known that morning.
select
    d.game_id,
    d.date,
    d.game_number,
    d.opponent_code,
    d.location,
    d.rest_days,
    count(*) filter (where g.minutes > 0) as players_used,
    sum(g.minutes) as team_minutes,
    sum(g.points) as points,
    sum(g.assists) as assists,
    sum(g.rebounds) as rebounds,
    sum(g.turnovers) as turnovers,
    sum(g.deflections) as deflections,
    sum(g.assists) / nullif(sum(g.turnovers), 0) as assist_to_turnover,
    -- Shot attempts are not simulated, so eFG% is weighted by minutes, not by shots.
    sum(g.efg_pct * g.minutes) / nullif(sum(g.minutes) filter (where g.efg_pct is not null), 0) as minutes_weighted_efg,
    avg(g.readiness_score) filter (where g.minutes > 0) as mean_readiness_of_players_used,
    count(*) filter (where g.minutes > 0 and g.readiness_status in ('Monitor', 'Discuss')) as flagged_players_used
from {{ ref('dim_game') }} as d
inner join {{ ref('fct_player_game') }} as g using (game_id)
group by all
