-- Question: Does team output differ with days of rest? (association only; groups are small)
-- Techniques: grouping on a derived window result, spread next to the mean
select
    rest_days,
    count(*) as games,
    round(avg(points), 1) as mean_points,
    round(stddev_samp(points), 1) as sd_points,
    round(avg(turnovers), 1) as mean_turnovers,
    round(avg(minutes_weighted_efg), 3) as mean_efg
from marts.mart_game_team
where rest_days is not null
group by rest_days
order by rest_days;
