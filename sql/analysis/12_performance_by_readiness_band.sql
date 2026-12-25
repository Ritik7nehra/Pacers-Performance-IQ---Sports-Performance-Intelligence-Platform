-- Question: Does game output differ by that morning's status? (association only)
-- Techniques: minutes-weighted average, filtered join output
select
    readiness_status,
    count(*) as player_games,
    round(sum(performance_index_per36 * minutes) / sum(minutes), 2) as minutes_weighted_index_per36,
    round(avg(efg_pct), 3) as mean_efg,
    round(avg(minutes), 1) as mean_minutes
from marts.fct_player_game
where minutes >= 10 and readiness_status != 'Building baseline'
group by readiness_status
order by player_games desc;
