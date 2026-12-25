DROP VIEW IF EXISTS vw_latest_team_status;
CREATE VIEW vw_latest_team_status AS
WITH latest AS (
    SELECT MAX(date) AS latest_date FROM mart_daily_status
)
SELECT
    d.date,
    d.athlete_id,
    d.display_name,
    d.position_group,
    d.role_tier,
    ROUND(d.readiness_score, 1) AS readiness_score,
    d.readiness_status,
    d.top_contributing_factor,
    d.data_confidence,
    ROUND(d.sleep_hours, 2) AS sleep_hours,
    ROUND(d.fatigue_1_10, 1) AS fatigue_1_10,
    ROUND(d.soreness_1_10, 1) AS soreness_1_10,
    ROUND(d.jump_height_cm, 1) AS jump_height_cm,
    ROUND(d.external_load_au, 1) AS external_load_au,
    d.action_note
FROM mart_daily_status d
JOIN latest l ON d.date = l.latest_date;

DROP VIEW IF EXISTS vw_latest_test_signals;
CREATE VIEW vw_latest_test_signals AS
WITH ranked AS (
    SELECT
        t.*,
        ROW_NUMBER() OVER (
            PARTITION BY athlete_id, test_name, metric_name, side
            ORDER BY date DESC
        ) AS recency_rank
    FROM mart_test_change t
)
SELECT * FROM ranked WHERE recency_rank = 1;

DROP VIEW IF EXISTS vw_latest_movement;
CREATE VIEW vw_latest_movement AS
WITH ranked AS (
    SELECT
        m.*,
        ROW_NUMBER() OVER (
            PARTITION BY athlete_id, movement_type
            ORDER BY date DESC
        ) AS recency_rank
    FROM mart_movement_session m
)
SELECT * FROM ranked WHERE recency_rank = 1;

DROP VIEW IF EXISTS vw_game_performance_bridge;
CREATE VIEW vw_game_performance_bridge AS
SELECT
    g.game_id,
    g.date,
    g.athlete_id,
    a.display_name,
    a.position_group,
    g.opponent_code,
    g.location,
    g.minutes,
    g.performance_index_per36,
    g.efg_pct,
    g.readiness_score,
    g.readiness_status,
    g.top_contributing_factor,
    g.load_7d_sum,
    g.exposure_ratio_7d_to_28d
FROM mart_game_readiness g
JOIN dim_athlete a USING (athlete_id)
WHERE g.minutes > 0;

DROP VIEW IF EXISTS vw_staff_action_queue;
CREATE VIEW vw_staff_action_queue AS
SELECT
    date,
    athlete_id,
    display_name,
    position_group,
    readiness_score,
    readiness_status,
    top_contributing_factor,
    data_confidence,
    action_note
FROM mart_daily_status
WHERE date = (SELECT MAX(date) FROM mart_daily_status)
  AND readiness_status IN ('Discuss', 'Monitor')
ORDER BY
    CASE readiness_status WHEN 'Discuss' THEN 1 ELSE 2 END,
    readiness_score ASC;
