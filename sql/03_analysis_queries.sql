-- 1) Morning performance-staff action queue
SELECT * FROM vw_staff_action_queue;

-- 2) Athletes with deviations in more than one monitoring domain
SELECT
    date,
    athlete_id,
    display_name,
    readiness_score,
    readiness_status,
    (CASE WHEN sleep_z <= -1.0 THEN 1 ELSE 0 END
     + CASE WHEN fatigue_z >= 1.0 THEN 1 ELSE 0 END
     + CASE WHEN soreness_z >= 1.0 THEN 1 ELSE 0 END
     + CASE WHEN cmj_z <= -1.0 THEN 1 ELSE 0 END
     + CASE WHEN rsi_z <= -1.0 THEN 1 ELSE 0 END
     + CASE WHEN load_z >= 1.5 THEN 1 ELSE 0 END) AS deviating_domains
FROM mart_daily_status
WHERE date = (SELECT MAX(date) FROM mart_daily_status)
ORDER BY deviating_domains DESC, readiness_score ASC;

-- 3) Latest athlete-test changes that exceeded measurement-aware demo thresholds
SELECT
    date,
    athlete_id,
    test_name,
    metric_name,
    side,
    ROUND(session_mean, 3) AS current_value,
    ROUND(baseline_mean_28d, 3) AS recent_baseline,
    ROUND(performance_change_pct, 2) AS performance_change_pct,
    change_signal
FROM vw_latest_test_signals
WHERE exceeds_demo_threshold = 1
ORDER BY change_signal, ABS(performance_change_pct) DESC;

-- 4) Descriptive game-performance bridge (association, not causation)
SELECT
    position_group,
    readiness_status,
    COUNT(*) AS player_games,
    ROUND(AVG(performance_index_per36), 2) AS avg_performance_index_per36,
    ROUND(AVG(efg_pct), 3) AS avg_efg_pct
FROM vw_game_performance_bridge
GROUP BY position_group, readiness_status
ORDER BY position_group, readiness_status;

-- 5) Latest movement-screening summary
SELECT
    m.date,
    m.athlete_id,
    a.display_name,
    a.position_group,
    ROUND(m.movement_quality_score, 1) AS movement_quality_score,
    ROUND(m.landing_asymmetry_pct, 1) AS landing_asymmetry_pct,
    ROUND(m.trunk_lean_deg, 1) AS trunk_lean_deg,
    ROUND(m.pose_confidence, 2) AS pose_confidence,
    m.movement_flag
FROM vw_latest_movement m
JOIN dim_athlete a USING (athlete_id)
ORDER BY movement_quality_score ASC;
