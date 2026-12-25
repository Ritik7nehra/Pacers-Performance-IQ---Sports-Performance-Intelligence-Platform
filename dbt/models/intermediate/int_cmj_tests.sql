-- Countermovement-jump test days only. Baselines are built over TESTS, not
-- calendar days, so a carried-forward value is never counted twice.
with tests as (
    select
        athlete_id,
        date,
        avg(session_mean) filter (where metric_name = 'jump_height_cm') as jump_height_cm,
        avg(session_mean) filter (where metric_name = 'rsi_mod') as rsi_mod,
        avg(session_mean) filter (where metric_name = 'peak_power_w_per_kg') as peak_power_w_per_kg
    from {{ ref('int_test_sessions') }}
    where test_name = 'CMJ' and side = 'Bilateral'
    group by athlete_id, date
)

select
    *,
    {{ robust_z('jump_height_cm', var('test_baseline_sessions'), var('minimum_test_baseline')) }} as cmj_z,
    {{ robust_z('rsi_mod', var('test_baseline_sessions'), var('minimum_test_baseline')) }} as rsi_z
from tests
