-- Question: Whose last five games are furthest from their own season level?
-- Techniques: ROW_NUMBER to mark recent games, FILTER, HAVING
with appearances as (
    select
        athlete_id,
        performance_index_per36,
        row_number() over (partition by athlete_id order by date desc) as games_ago
    from marts.fct_player_game
    where minutes >= 10
)

select
    a.athlete_id,
    d.display_name,
    count(*) as games,
    round(avg(a.performance_index_per36), 1) as season_index_per36,
    round(avg(a.performance_index_per36) filter (where a.games_ago <= 5), 1) as last_five_index_per36,
    round(
        avg(a.performance_index_per36) filter (where a.games_ago <= 5) - avg(a.performance_index_per36), 1
    ) as difference
from appearances as a
inner join marts.dim_athlete as d using (athlete_id)
group by a.athlete_id, d.display_name
having count(*) >= 10
order by abs(difference) desc;
