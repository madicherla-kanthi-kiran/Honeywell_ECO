"""
Sensor Data Collector Module.
Extracts, normalizes, and persists sensor telemetry from EnergyPlus simulation
timesteps into the SQLite state database.
"""

from typing import Dict, Any, Optional
from database.history import SimulationDB


class SensorDataCollector:
    """
    Collects and normalizes sensor telemetry from each simulation timestep.
    Writes structured readings to the state database for MCP tool access
    and dashboard rendering.
    """

    def __init__(self, db: Optional[SimulationDB] = None):
        self.db = db or SimulationDB()
        self.step_count = 0

    def collect_step(self, run_id: str, telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """
        Processes a single simulation timestep's telemetry:
        1. Normalizes the nested telemetry dict into flat sensor readings.
        2. Persists to SQLite database.
        3. Returns the normalized flat dict for downstream consumers.
        """
        self.step_count += 1

        # Persist to database
        self.db.log_sensor_reading(run_id, self.step_count, telemetry)

        # Return normalized flat representation
        return self.normalize_telemetry(telemetry)

    @staticmethod
    def normalize_telemetry(telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """
        Converts nested simulation telemetry into a flat sensor dict
        matching the spec's sensor collector output format.
        """
        outdoor = telemetry.get("outdoor", {})
        ai = telemetry.get("ai", {})
        baseline = telemetry.get("baseline", {})

        return {
            "zone_temperature": ai.get("temp"),
            "humidity": outdoor.get("rh"),
            "pmv": ai.get("pmv"),
            "occupancy": telemetry.get("occupants", 0),
            "hvac_status": "COOLING" if ai.get("power_kw", 0) > 0.5 else "IDLE",
            "electricity_usage_kw": ai.get("power_kw"),
            "weather": {
                "outdoor_temp": outdoor.get("temp"),
                "solar_radiation": outdoor.get("solar_w_m2"),
                "carbon_intensity": outdoor.get("carbon_intensity_g_kwh")
            },
            "time": {
                "minute": telemetry.get("minute"),
                "hour": telemetry.get("hour")
            },
            "co2_ppm": ai.get("co2"),
            "cooling_setpoint": ai.get("cooling_sp"),
            "heating_setpoint": ai.get("heating_sp"),
            "ventilation_rate": ai.get("vent_rate"),
            "economizer_active": ai.get("economizer", False),
            "cumulative_kwh": ai.get("cum_kwh"),
            "cumulative_carbon_kg": ai.get("cum_carbon_kg"),
            # Baseline comparison
            "baseline_temp": baseline.get("temp"),
            "baseline_kwh": baseline.get("cum_kwh"),
            "baseline_power_kw": baseline.get("power_kw")
        }

    def reset(self):
        """Resets the step counter."""
        self.step_count = 0
