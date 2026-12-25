-- Player-games joined to what was known that morning (pre-game, so no leakage).
select
    g.game_id,
    g.date,
    g.athlete_id,
    g.opponent_code,
    g.location,
    g.minutes,
    g.points,
    g.assists,
    g.rebounds,
    g.turnovers,
    g.deflections,
    g.efg_pct,
    g.usage_rate,
    g.estimated_possessions,
    g.performance_index_per36,
    r.readiness_score,
    r.readiness_status,
    r.data_confidence,
    r.load_7d_sum,
    r.sleep_hours,
    r.fatigue
from {{ ref('stg_player_games') }} as g
left join {{ ref('fct_daily_readiness') }} as r using (date, athlete_id)
