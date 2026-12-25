select
    cast(date as date) as date,
    athlete_id,
    cast(sleep_hours as double) as sleep_hours,
    cast(sleep_quality_1_10 as double) as sleep_quality,
    cast(fatigue_1_10 as double) as fatigue,
    cast(soreness_1_10 as double) as soreness,
    cast(stress_1_10 as double) as stress,
    cast(mood_1_10 as double) as mood,
    cast(survey_complete as integer) as survey_complete
from {{ source('clean', 'wellness') }}
