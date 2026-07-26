-- ============================================================
-- SmartBuildingAI Database Schema
-- SQLite Database for Simulation State, Sensor Telemetry,
-- Control Actions, and Run Metadata
-- ============================================================

-- Simulation run metadata
CREATE TABLE IF NOT EXISTS simulation_runs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          TEXT UNIQUE NOT NULL,
    start_time      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    end_time        TIMESTAMP,
    duration_hours  REAL,
    total_steps     INTEGER DEFAULT 0,
    mode            TEXT DEFAULT 'physics',       -- 'physics' | 'energyplus'
    idf_path        TEXT,
    config_snapshot TEXT,                          -- JSON snapshot of config.yaml at run start
    status          TEXT DEFAULT 'RUNNING'         -- 'RUNNING' | 'COMPLETED' | 'FAILED'
);

-- Continuous sensor telemetry readings (one row per timestep)
CREATE TABLE IF NOT EXISTS sensor_readings (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id                  TEXT NOT NULL,
    step_index              INTEGER NOT NULL,
    timestamp               TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    simulation_minute       INTEGER NOT NULL,
    simulation_hour         REAL NOT NULL,

    -- Outdoor conditions
    outdoor_temp_c          REAL,
    outdoor_rh_pct          REAL,
    outdoor_solar_w_m2      REAL,
    carbon_intensity_g_kwh  REAL,

    -- Occupancy
    occupant_count          INTEGER,

    -- Baseline zone state
    baseline_temp_c         REAL,
    baseline_co2_ppm        REAL,
    baseline_pmv            REAL,
    baseline_power_kw       REAL,
    baseline_cum_kwh        REAL,
    baseline_cum_carbon_kg  REAL,

    -- AI-controlled zone state
    ai_temp_c               REAL,
    ai_co2_ppm              REAL,
    ai_pmv                  REAL,
    ai_power_kw             REAL,
    ai_cum_kwh              REAL,
    ai_cum_carbon_kg        REAL,
    ai_cooling_sp           REAL,
    ai_heating_sp           REAL,
    ai_vent_rate            REAL,
    ai_economizer           BOOLEAN DEFAULT 0,

    -- Computed savings
    kwh_saved               REAL,
    kwh_savings_pct         REAL,
    carbon_saved_kg         REAL,
    carbon_savings_pct      REAL,

    FOREIGN KEY (run_id) REFERENCES simulation_runs(run_id)
);

-- AI control actions (ECMs applied per timestep)
CREATE TABLE IF NOT EXISTS control_actions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id              TEXT NOT NULL,
    step_index          INTEGER NOT NULL,
    timestamp           TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    simulation_hour     REAL NOT NULL,

    -- ECM setpoints applied
    cooling_setpoint    REAL NOT NULL,
    heating_setpoint    REAL NOT NULL,
    ventilation_rate    REAL,
    economizer_active   BOOLEAN DEFAULT 0,

    -- Decision metadata
    strategy_reason     TEXT,
    llm_used            BOOLEAN DEFAULT 0,
    injection_status    TEXT DEFAULT 'INJECTED',

    -- Telemetry snapshot at decision time
    zone_temp_c         REAL,
    zone_co2_ppm        REAL,
    zone_pmv            REAL,
    outdoor_temp_c      REAL,
    carbon_intensity    REAL,
    occupant_count      INTEGER,

    FOREIGN KEY (run_id) REFERENCES simulation_runs(run_id)
);

-- Create indices for common queries
CREATE INDEX IF NOT EXISTS idx_sensor_run    ON sensor_readings(run_id);
CREATE INDEX IF NOT EXISTS idx_sensor_hour   ON sensor_readings(simulation_hour);
CREATE INDEX IF NOT EXISTS idx_control_run   ON control_actions(run_id);
CREATE INDEX IF NOT EXISTS idx_control_hour  ON control_actions(simulation_hour);
