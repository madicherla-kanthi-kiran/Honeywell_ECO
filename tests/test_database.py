"""
Tests for the database history module.
"""

import os
import pytest
from database.history import SimulationDB


@pytest.fixture
def temp_db(tmp_path):
    """Creates a temporary database for testing."""
    db_path = os.path.join(tmp_path, "test.db")
    schema_path = "database/schema.sql"
    return SimulationDB(db_path=db_path, schema_path=schema_path)


def test_create_run(temp_db):
    run_id = temp_db.create_run(duration_hours=24.0, mode="physics")
    assert run_id is not None
    assert len(run_id) == 8


def test_log_sensor_reading(temp_db):
    run_id = temp_db.create_run()
    telemetry = {
        "minute": 15, "hour": 0.25,
        "outdoor": {"temp": 18.0, "rh": 65.0, "solar_w_m2": 0.0, "carbon_intensity_g_kwh": 380.0},
        "occupants": 2,
        "baseline": {"temp": 22.0, "co2": 420.0, "pmv": 0.0, "power_kw": 1.2, "cum_kwh": 0.3, "cum_carbon_kg": 0.1},
        "ai": {"temp": 22.0, "co2": 420.0, "pmv": 0.0, "power_kw": 1.0, "cum_kwh": 0.25, "cum_carbon_kg": 0.09,
               "cooling_sp": 24.0, "heating_sp": 21.0, "vent_rate": 0.6, "economizer": False},
        "savings": {"kwh_saved": 0.05, "percent_kwh": 16.7, "carbon_saved_kg": 0.01, "percent_carbon": 10.0}
    }
    temp_db.log_sensor_reading(run_id, 1, telemetry)

    history = temp_db.get_history(run_id)
    assert len(history) == 1
    assert history[0]["simulation_hour"] == 0.25


def test_log_control_action(temp_db):
    run_id = temp_db.create_run()
    control_log = {
        "hour": 0.25,
        "ecm_applied": {"cooling_setpoint": 24.5, "heating_setpoint": 20.5,
                        "ventilation_rate": 0.5, "economizer_active": False},
        "telemetry_summary": {"t_zone": 22.0, "co2_ppm": 420.0, "pmv": 0.0,
                              "t_out": 18.0, "carbon_g_kwh": 380.0},
        "reasoning": "Standard comfort control",
        "llm_used": False,
        "injection_status": "INJECTED"
    }
    temp_db.log_control_action(run_id, 1, control_log)

    actions = temp_db.get_control_history(run_id)
    assert len(actions) == 1
    assert actions[0]["cooling_setpoint"] == 24.5


def test_complete_run(temp_db):
    run_id = temp_db.create_run()
    temp_db.complete_run(run_id, 96)

    runs = temp_db.get_all_runs()
    assert len(runs) == 1
    assert runs[0]["status"] == "COMPLETED"
    assert runs[0]["total_steps"] == 96


def test_get_latest_state(temp_db):
    run_id = temp_db.create_run()

    # Log two readings
    for i in range(2):
        telemetry = {
            "minute": (i + 1) * 15, "hour": (i + 1) * 0.25,
            "outdoor": {"temp": 18.0 + i, "rh": 65.0, "solar_w_m2": 0.0, "carbon_intensity_g_kwh": 380.0},
            "occupants": 2,
            "baseline": {"temp": 22.0, "co2": 420.0, "pmv": 0.0, "power_kw": 1.2, "cum_kwh": 0.3, "cum_carbon_kg": 0.1},
            "ai": {"temp": 22.0 + i, "co2": 420.0, "pmv": 0.0, "power_kw": 1.0, "cum_kwh": 0.25, "cum_carbon_kg": 0.09,
                   "cooling_sp": 24.0, "heating_sp": 21.0, "vent_rate": 0.6, "economizer": False},
            "savings": {"kwh_saved": 0.05, "percent_kwh": 16.7, "carbon_saved_kg": 0.01, "percent_carbon": 10.0}
        }
        temp_db.log_sensor_reading(run_id, i + 1, telemetry)

    latest = temp_db.get_latest_state(run_id)
    assert latest is not None
    assert latest["step_index"] == 2
