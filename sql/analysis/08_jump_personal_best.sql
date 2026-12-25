-- Question: How close is each athlete to their season-best jump?
-- Techniques: running MAX window, ratio to best
with tests as (
    select
        athlete_id,
        date,
        session_mean as jump_height_cm,
        max(session_mean) over (
            partition by athlete_id order by date rows between unbounded preceding and current row
        ) as best_to_date
    from marts.fct_test_session
    where test_name = 'CMJ' and metric_name = 'jump_height_cm'
)

select
    athlete_id,
    date,
    round(jump_height_cm, 1) as latest_cm,
    round(best_to_date, 1) as season_best_cm,
    round(100 * jump_height_cm / best_to_date, 1) as pct_of_best
from tests
qualify row_number() over (partition by athlete_id order by date desc) = 1
order by pct_of_best;
