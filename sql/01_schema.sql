-- Source-layer schema. build_warehouse.py runs this first and then loads the
-- CSV files INTO these tables, so keys and checks are enforced, not decorative.

CREATE TABLE dim_athlete (
    athlete_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    position_group TEXT NOT NULL CHECK (position_group IN ('Guard', 'Wing', 'Big')),
    role_tier TEXT NOT NULL,
    dominant_side TEXT CHECK (dominant_side IN ('Left', 'Right')),
    height_cm REAL CHECK (height_cm BETWEEN 150 AND 250),
    mass_kg REAL CHECK (mass_kg BETWEEN 50 AND 180),
    data_classification TEXT NOT NULL
);

CREATE TABLE dim_date (
    date TEXT PRIMARY KEY,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL,
    month_name TEXT NOT NULL,
    iso_week INTEGER NOT NULL,
    day_of_week INTEGER NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),
    day_name TEXT NOT NULL,
    is_game_day INTEGER NOT NULL CHECK (is_game_day IN (0, 1))
);

CREATE TABLE dim_game (
    game_id TEXT PRIMARY KEY,
    date TEXT NOT NULL UNIQUE REFERENCES dim_date (date),
    opponent_code TEXT NOT NULL,
    location TEXT NOT NULL CHECK (location IN ('Home', 'Away')),
    game_number INTEGER NOT NULL
);

CREATE TABLE fact_session (
    session_id TEXT PRIMARY KEY,
    date TEXT NOT NULL REFERENCES dim_date (date),
    athlete_id TEXT NOT NULL REFERENCES dim_athlete (athlete_id),
    session_type TEXT NOT NULL,
    session_minutes REAL CHECK (session_minutes BETWEEN 0 AND 240),
    session_rpe REAL CHECK (session_rpe BETWEEN 0 AND 10),
    srpe_load_au REAL CHECK (srpe_load_au >= 0),
    external_load_au REAL CHECK (external_load_au >= 0),
    high_accel_count REAL,
    high_decel_count REAL,
    jump_count REAL,
    high_speed_distance_m REAL,
    game_id TEXT REFERENCES dim_game (game_id),
    source_system TEXT,
    UNIQUE (date, athlete_id)
);

CREATE TABLE fact_wellness (
    date TEXT NOT NULL REFERENCES dim_date (date),
    athlete_id TEXT NOT NULL REFERENCES dim_athlete (athlete_id),
    sleep_hours REAL CHECK (sleep_hours BETWEEN 0 AND 16),
    sleep_quality_1_10 REAL CHECK (sleep_quality_1_10 BETWEEN 1 AND 10),
    fatigue_1_10 REAL CHECK (fatigue_1_10 BETWEEN 1 AND 10),
    soreness_1_10 REAL CHECK (soreness_1_10 BETWEEN 1 AND 10),
    stress_1_10 REAL CHECK (stress_1_10 BETWEEN 1 AND 10),
    mood_1_10 REAL CHECK (mood_1_10 BETWEEN 1 AND 10),
    survey_complete INTEGER CHECK (survey_complete IN (0, 1)),
    source_system TEXT,
    PRIMARY KEY (date, athlete_id)
);

CREATE TABLE fact_test_trial (
    test_session_id TEXT NOT NULL,
    date TEXT NOT NULL REFERENCES dim_date (date),
    athlete_id TEXT NOT NULL REFERENCES dim_athlete (athlete_id),
    test_name TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    trial_number INTEGER NOT NULL CHECK (trial_number >= 1),
    side TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT,
    device TEXT,
    source_system TEXT,
    PRIMARY KEY (test_session_id, metric_name, trial_number)
);

CREATE TABLE fact_movement_trial (
    movement_trial_id TEXT PRIMARY KEY,
    date TEXT NOT NULL REFERENCES dim_date (date),
    athlete_id TEXT NOT NULL REFERENCES dim_athlete (athlete_id),
    movement_type TEXT NOT NULL,
    trial_number INTEGER NOT NULL,
    camera_view TEXT,
    knee_flexion_left_deg REAL,
    knee_flexion_right_deg REAL,
    hip_flexion_left_deg REAL,
    hip_flexion_right_deg REAL,
    trunk_lean_deg REAL,
    knee_separation_ratio REAL,
    landing_asymmetry_pct REAL CHECK (landing_asymmetry_pct BETWEEN 0 AND 100),
    contact_time_ms REAL,
    movement_quality_score REAL CHECK (movement_quality_score BETWEEN 0 AND 100),
    pose_confidence REAL CHECK (pose_confidence BETWEEN 0 AND 1),
    source_system TEXT,
    clinical_use TEXT
);

CREATE TABLE fact_game_performance (
    game_id TEXT NOT NULL REFERENCES dim_game (game_id),
    date TEXT NOT NULL REFERENCES dim_date (date),
    athlete_id TEXT NOT NULL REFERENCES dim_athlete (athlete_id),
    opponent_code TEXT,
    location TEXT,
    minutes REAL CHECK (minutes BETWEEN 0 AND 64),
    points REAL,
    assists REAL,
    rebounds REAL,
    turnovers REAL,
    deflections REAL,
    efg_pct REAL CHECK (efg_pct BETWEEN 0 AND 1.5),
    usage_rate REAL CHECK (usage_rate BETWEEN 0 AND 1),
    estimated_possessions REAL,
    performance_index_per36 REAL,
    source_system TEXT,
    PRIMARY KEY (game_id, athlete_id)
);

CREATE INDEX idx_session_athlete_date ON fact_session (athlete_id, date);
CREATE INDEX idx_wellness_athlete_date ON fact_wellness (athlete_id, date);
CREATE INDEX idx_test_athlete_date ON fact_test_trial (athlete_id, date);
CREATE INDEX idx_movement_athlete_date ON fact_movement_trial (athlete_id, date);
CREATE INDEX idx_game_perf_athlete_date ON fact_game_performance (athlete_id, date);
