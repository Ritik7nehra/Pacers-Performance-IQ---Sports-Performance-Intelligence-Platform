-- Question: How has team output moved over the last five games?
-- Techniques: moving window frame, running total
select
    game_number,
    date,
    opponent_code,
    location,
    round(points, 1) as points,
    round(avg(points) over last_five, 1) as points_5_game_average,
    round(avg(turnovers) over last_five, 1) as turnovers_5_game_average,
    round(avg(minutes_weighted_efg) over last_five, 3) as efg_5_game_average,
    round(sum(points) over (order by date), 0) as points_to_date
from marts.mart_game_team
window last_five as (order by date rows between 4 preceding and current row)
order by date;
