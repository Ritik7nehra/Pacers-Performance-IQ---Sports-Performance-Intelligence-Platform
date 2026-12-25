-- Question: Is anyone missing enough wellness surveys to weaken their baseline?
-- Techniques: monthly aggregation, HAVING on a rate
select
    athlete_id,
    date_trunc('month', date) as month_start,
    count(*) as days,
    sum(survey_complete) as surveys_completed,
    round(100.0 * sum(survey_complete) / count(*), 1) as compliance_pct
from marts.fct_daily_readiness
group by athlete_id, month_start
having 100.0 * sum(survey_complete) / count(*) < 100
order by compliance_pct, month_start;
