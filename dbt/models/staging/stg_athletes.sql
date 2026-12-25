select
    athlete_id,
    display_name,
    position_group,
    role_tier,
    dominant_side,
    cast(height_cm as double) as height_cm,
    cast(mass_kg as double) as mass_kg,
    data_classification
from {{ source('clean', 'athletes') }}
