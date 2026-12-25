-- Reference schema for the portfolio warehouse.
-- The build script recreates these tables from CSV so the demo is reproducible.

CREATE TABLE IF NOT EXISTS dim_athlete (
    athlete_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    position_group TEXT NOT NULL,
    role_tier TEXT NOT NULL,
    dominant_side TEXT,
    height_cm REAL,
    mass_kg REAL,
    data_classification TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_game (
    game_id TEXT PRIMARY KEY,
    date TEXT NOT NULL,
    opponent_code TEXT NOT NULL,
    location TEXT NOT NULL,
    game_number INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_session (
    session_id TEXT PRIMARY KEY,
    date TEXT NOT NULL,
    athlete_id TEXT NOT NULL,
    session_type TEXT NOT NULL,
    session_minutes REAL,
    session_rpe REAL,
    srpe_load_au REAL,
    external_load_au REAL,
    high_accel_count REAL,
    high_decel_count REAL,
    jump_count REAL,
    high_speed_distance_m REAL,
    game_id TEXT,
    source_system TEXT,
    FOREIGN KEY (athlete_id) REFERENCES dim_athlete(athlete_id),
    FOREIGN KEY (game_id) REFERENCES dim_game(game_id)
);

CREATE TABLE IF NOT EXISTS fact_wellness (
    date TEXT NOT NULL,
    athlete_id TEXT NOT NULL,
    sleep_hours REAL,
    sleep_quality_1_10 REAL,
    fatigue_1_10 REAL,
    soreness_1_10 REAL,
    stress_1_10 REAL,
    mood_1_10 REAL,
    survey_complete INTEGER,
    source_system TEXT,
    PRIMARY KEY (date, athlete_id),
    FOREIGN KEY (athlete_id) REFERENCES dim_athlete(athlete_id)
);

CREATE TABLE IF NOT EXISTS fact_test_trial (
    test_session_id TEXT NOT NULL,
    date TEXT NOT NULL,
    athlete_id TEXT NOT NULL,
    test_name TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    trial_number INTEGER NOT NULL,
    side TEXT NOT NULL,
    value REAL,
    unit TEXT,
    device TEXT,
    source_system TEXT,
    PRIMARY KEY (test_session_id, metric_name, trial_number),
    FOREIGN KEY (athlete_id) REFERENCES dim_athlete(athlete_id)
);

CREATE TABLE IF NOT EXISTS fact_movement_trial (
    movement_trial_id TEXT PRIMARY KEY,
    date TEXT NOT NULL,
    athlete_id TEXT NOT NULL,
    movement_type TEXT NOT NULL,
    trial_number INTEGER NOT NULL,
    camera_view TEXT,
    knee_flexion_left_deg REAL,
    knee_flexion_right_deg REAL,
    hip_flexion_left_deg REAL,
    hip_flexion_right_deg REAL,
    trunk_lean_deg REAL,
    knee_separation_ratio REAL,
    landing_asymmetry_pct REAL,
    contact_time_ms REAL,
    movement_quality_score REAL,
    pose_confidence REAL,
    source_system TEXT,
    clinical_use TEXT,
    FOREIGN KEY (athlete_id) REFERENCES dim_athlete(athlete_id)
);
