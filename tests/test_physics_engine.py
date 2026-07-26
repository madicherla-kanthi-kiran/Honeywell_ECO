"""
Unit tests for BuildingPhysicsEngine module.
"""

import pytest
from src.engine.physics_simulator import BuildingPhysicsEngine

def test_physics_engine_initialization():
    engine = BuildingPhysicsEngine()
    assert engine.zone_area == 500.0
    assert engine.zone_volume == 1500.0
    assert engine.state_baseline["temp"] == 22.0

def test_pmv_calculation():
    # Ideal temperature ~23.5 C should yield PMV near 0.0
    pmv_ideal = BuildingPhysicsEngine.calculate_pmv(23.5, 50.0)
    assert -0.3 <= pmv_ideal <= 0.3

    # High temperature 29.0 C should yield positive PMV
    pmv_hot = BuildingPhysicsEngine.calculate_pmv(29.0, 50.0)
    assert pmv_hot > 0.8

def test_physics_step_execution():
    engine = BuildingPhysicsEngine()
    step_data = engine.step(minutes_delta=15.0)

    assert "baseline" in step_data
    assert "ai" in step_data
    assert "outdoor" in step_data
    assert step_data["baseline"]["power_kw"] >= 0.0
    assert step_data["ai"]["power_kw"] >= 0.0

def test_carbon_intensity_cycle():
    # Hour 12 (solar peak) carbon intensity should be lower than hour 18 (evening peak)
    carbon_noon = BuildingPhysicsEngine.get_grid_carbon_intensity(12.0)
    carbon_evening = BuildingPhysicsEngine.get_grid_carbon_intensity(18.0)
    assert carbon_noon < carbon_evening
