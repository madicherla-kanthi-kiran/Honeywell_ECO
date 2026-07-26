"""
SmartBuildingAI Simulation Database Manager.
Handles SQLite storage for sensor telemetry, control actions, and run metadata.
Supports both synchronous (CLI) and asynchronous (FastAPI) operation modes.
"""

import os
import json
import uuid
import sqlite3
from datetime import datetime
from typing import Dict, Any, List, Optional


class SimulationDB:
    """
    SQLite database manager for storing and querying simulation history.
    Provides methods for logging sensor readings, control actions,
    and computing aggregate metrics across simulation runs.
    """

    def __init__(self, db_path: str = "database/smartbuilding.db", schema_path: str = "database/schema.sql"):
        self.db_path = db_path
        self.schema_path = schema_path
        self._ensure_directory()
        self.init_db()

    def _ensure_directory(self):
        """Creates the database directory if it doesn't exist."""
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)

    def _get_connection(self) -> sqlite3.Connection:
        """Creates a new SQLite connection with row factory."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def init_db(self):
        """Initializes the database schema from SQL file."""
        conn = self._get_connection()
        try:
            if os.path.exists(self.schema_path):
                with open(self.schema_path, 'r', encoding='utf-8') as f:
                    conn.executescript(f.read())
            conn.commit()
        finally:
            conn.close()

    def create_run(self, duration_hours: float = 24.0, mode: str = "physics",
                   idf_path: str = "", config: Optional[Dict] = None) -> str:
        """Creates a new simulation run record and returns the run_id."""
        run_id = str(uuid.uuid4())[:8]
        conn = self._get_connection()
        try:
            conn.execute(
                """INSERT INTO simulation_runs (run_id, duration_hours, mode, idf_path, config_snapshot)
                   VALUES (?, ?, ?, ?, ?)""",
                (run_id, duration_hours, mode, idf_path, json.dumps(config or {}))
            )
            conn.commit()
        finally:
            conn.close()
        return run_id

    def complete_run(self, run_id: str, total_steps: int):
        """Marks a simulation run as completed."""
        conn = self._get_connection()
        try:
            conn.execute(
                """UPDATE simulation_runs SET status='COMPLETED', end_time=CURRENT_TIMESTAMP,
                   total_steps=? WHERE run_id=?""",
                (total_steps, run_id)
            )
            conn.commit()
        finally:
            conn.close()

    def fail_run(self, run_id: str):
        """Marks a simulation run as failed."""
        conn = self._get_connection()
        try:
            conn.execute(
                "UPDATE simulation_runs SET status='FAILED', end_time=CURRENT_TIMESTAMP WHERE run_id=?",
                (run_id,)
            )
            conn.commit()
        finally:
            conn.close()

    def log_sensor_reading(self, run_id: str, step_index: int, telemetry: Dict[str, Any]):
        """Logs a single timestep's sensor telemetry data."""
        outdoor = telemetry.get("outdoor", {})
        baseline = telemetry.get("baseline", {})
        ai = telemetry.get("ai", {})
        savings = telemetry.get("savings", {})

        conn = self._get_connection()
        try:
            conn.execute(
                """INSERT INTO sensor_readings (
                    run_id, step_index, simulation_minute, simulation_hour,
                    outdoor_temp_c, outdoor_rh_pct, outdoor_solar_w_m2, carbon_intensity_g_kwh,
                    occupant_count,
                    baseline_temp_c, baseline_co2_ppm, baseline_pmv, baseline_power_kw,
                    baseline_cum_kwh, baseline_cum_carbon_kg,
                    ai_temp_c, ai_co2_ppm, ai_pmv, ai_power_kw,
                    ai_cum_kwh, ai_cum_carbon_kg,
                    ai_cooling_sp, ai_heating_sp, ai_vent_rate, ai_economizer,
                    kwh_saved, kwh_savings_pct, carbon_saved_kg, carbon_savings_pct
                ) VALUES (?,?,?,?, ?,?,?,?, ?, ?,?,?,?,?,?, ?,?,?,?,?,?, ?,?,?,?, ?,?,?,?)""",
                (
                    run_id, step_index,
                    telemetry.get("minute", 0), telemetry.get("hour", 0.0),
                    outdoor.get("temp"), outdoor.get("rh"),
                    outdoor.get("solar_w_m2"), outdoor.get("carbon_intensity_g_kwh"),
                    telemetry.get("occupants", 0),
                    baseline.get("temp"), baseline.get("co2"), baseline.get("pmv"),
                    baseline.get("power_kw"), baseline.get("cum_kwh"), baseline.get("cum_carbon_kg"),
                    ai.get("temp"), ai.get("co2"), ai.get("pmv"),
                    ai.get("power_kw"), ai.get("cum_kwh"), ai.get("cum_carbon_kg"),
                    ai.get("cooling_sp"), ai.get("heating_sp"),
                    ai.get("vent_rate"), 1 if ai.get("economizer") else 0,
                    savings.get("kwh_saved"), savings.get("percent_kwh"),
                    savings.get("carbon_saved_kg"), savings.get("percent_carbon")
                )
            )
            conn.commit()
        finally:
            conn.close()

    def log_control_action(self, run_id: str, step_index: int, control_log: Dict[str, Any]):
        """Logs an AI control action (ECM decision) for a timestep."""
        ecm = control_log.get("ecm_applied", {})
        telem = control_log.get("telemetry_summary", {})

        conn = self._get_connection()
        try:
            conn.execute(
                """INSERT INTO control_actions (
                    run_id, step_index, simulation_hour,
                    cooling_setpoint, heating_setpoint, ventilation_rate, economizer_active,
                    strategy_reason, llm_used, injection_status,
                    zone_temp_c, zone_co2_ppm, zone_pmv, outdoor_temp_c,
                    carbon_intensity, occupant_count
                ) VALUES (?,?,?, ?,?,?,?, ?,?,?, ?,?,?,?,?,?)""",
                (
                    run_id, step_index, control_log.get("hour", 0.0),
                    ecm.get("cooling_setpoint", 24.0),
                    ecm.get("heating_setpoint", 21.0),
                    ecm.get("ventilation_rate", 0.6),
                    1 if ecm.get("economizer_active") else 0,
                    control_log.get("reasoning", ""),
                    1 if control_log.get("llm_used") else 0,
                    control_log.get("injection_status", ""),
                    telem.get("t_zone"), telem.get("co2_ppm"), telem.get("pmv"),
                    telem.get("t_out"), telem.get("carbon_g_kwh"),
                    None  # occupant_count not in telemetry_summary
                )
            )
            conn.commit()
        finally:
            conn.close()

    def get_history(self, run_id: str, limit: int = 1000) -> List[Dict[str, Any]]:
        """Retrieves sensor reading history for a given run."""
        conn = self._get_connection()
        try:
            cursor = conn.execute(
                "SELECT * FROM sensor_readings WHERE run_id=? ORDER BY step_index LIMIT ?",
                (run_id, limit)
            )
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    def get_control_history(self, run_id: str) -> List[Dict[str, Any]]:
        """Retrieves control action history for a given run."""
        conn = self._get_connection()
        try:
            cursor = conn.execute(
                "SELECT * FROM control_actions WHERE run_id=? ORDER BY step_index",
                (run_id,)
            )
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    def get_latest_state(self, run_id: str) -> Optional[Dict[str, Any]]:
        """Returns the most recent sensor reading for a run."""
        conn = self._get_connection()
        try:
            cursor = conn.execute(
                "SELECT * FROM sensor_readings WHERE run_id=? ORDER BY step_index DESC LIMIT 1",
                (run_id,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def get_all_runs(self) -> List[Dict[str, Any]]:
        """Returns metadata for all simulation runs."""
        conn = self._get_connection()
        try:
            cursor = conn.execute("SELECT * FROM simulation_runs ORDER BY start_time DESC")
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    def export_csv(self, run_id: str, output_path: str = "energyplus/ai_results.csv"):
        """Exports sensor reading history for a run to CSV."""
        import csv
        history = self.get_history(run_id, limit=10000)
        if not history:
            return

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=history[0].keys())
            writer.writeheader()
            writer.writerows(history)
