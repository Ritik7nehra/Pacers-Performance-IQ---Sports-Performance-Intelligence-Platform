-- Question: Where does each athlete's latest jump sit within their position group?
-- Techniques: QUALIFY for latest test, PERCENT_RANK within partition
with latest as (
    select athlete_id, date, session_mean as jump_height_cm
    from marts.fct_test_session
    where test_name = 'CMJ' and metric_name = 'jump_height_cm'
    qualify row_number() over (partition by athlete_id order by date desc) = 1
)

select
    a.position_group,
    l.athlete_id,
    round(l.jump_height_cm, 1) as jump_height_cm,
    round(percent_rank() over (partition by a.position_group order by l.jump_height_cm), 2) as percentile_in_group
from latest as l
inner join marts.dim_athlete as a using (athlete_id)
order by a.position_group, percentile_in_group desc;
