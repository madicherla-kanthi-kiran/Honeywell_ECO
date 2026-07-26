"""
Tests for optimization modules.
"""

import pytest
from optimisation.hvac_optimizer import HVACOptimizer
from optimisation.comfort_model import ComfortModel
from optimisation.occupancy_predictor import OccupancyPredictor
from optimisation.weather_predictor import WeatherPredictor
from optimisation.carbon_optimizer import CarbonOptimizer


class TestHVACOptimizer:
    def test_optimizer_returns_valid_setpoints(self):
        optimizer = HVACOptimizer()
        telemetry = {
            "hour": 14.0,
            "occupants": 50,
            "outdoor": {"temp": 30.0, "carbon_intensity_g_kwh": 250.0},
            "ai": {"temp": 24.0, "co2": 500.0, "pmv": 0.2, "cooling_sp": 24.0, "heating_sp": 21.0}
        }
        result = optimizer.optimize(telemetry, electricity_price=0.12, carbon_intensity=250.0)

        assert 22.0 <= result["cooling_setpoint"] <= 28.0
        assert 17.5 <= result["heating_setpoint"] <= 22.0
        assert result["cooling_setpoint"] > result["heating_setpoint"] + 0.5

    def test_night_setback(self):
        optimizer = HVACOptimizer()
        telemetry = {
            "hour": 22.0,
            "occupants": 2,
            "outdoor": {"temp": 20.0, "carbon_intensity_g_kwh": 400.0},
            "ai": {"temp": 22.0, "co2": 420.0, "pmv": 0.0, "cooling_sp": 24.0, "heating_sp": 21.0}
        }
        result = optimizer.optimize(telemetry)
        assert result["cooling_setpoint"] == 27.5
        assert result["heating_setpoint"] == 17.5


class TestComfortModel:
    def test_pmv_neutral(self):
        model = ComfortModel()
        pmv = model.calculate_pmv(23.5, 50.0)
        assert -0.3 <= pmv <= 0.3

    def test_ppd_minimum(self):
        model = ComfortModel()
        ppd = model.calculate_ppd(0.0)
        assert ppd == 5.0  # Minimum PPD is 5%

    def test_adaptive_comfort(self):
        model = ComfortModel()
        low, high = model.adaptive_comfort_bounds(25.0)
        assert low < high
        assert 20.0 < low < 26.0

    def test_evaluate_comfort(self):
        model = ComfortModel()
        telemetry = {
            "ai": {"temp": 24.0, "co2": 500.0, "rh": 50.0},
            "outdoor": {"temp": 30.0, "rh": 40.0}
        }
        result = model.evaluate_comfort(telemetry)
        assert "pmv" in result
        assert "scores" in result
        assert result["scores"]["overall"] > 0


class TestOccupancyPredictor:
    def test_predict_current(self):
        pred = OccupancyPredictor()
        # Midday should have high occupancy
        occ = pred.predict_current(14.0)
        assert occ >= 40
        # Night should have low occupancy
        occ_night = pred.predict_current(2.0)
        assert occ_night <= 5

    def test_forecast(self):
        pred = OccupancyPredictor()
        forecast = pred.predict_next_hours(8.0, horizon_hours=4)
        assert len(forecast) == 4
        assert all("predicted_occupancy" in f for f in forecast)

    def test_ramp_direction(self):
        pred = OccupancyPredictor()
        assert pred.predict_ramp_direction(8.0) == "ramping_up"
        assert pred.predict_ramp_direction(17.5) == "ramping_down"


class TestWeatherPredictor:
    def test_diurnal_cycle(self):
        pred = WeatherPredictor()
        # Morning should be cooler than afternoon
        t_morning = pred.predict_outdoor_temp(6.0)
        t_afternoon = pred.predict_outdoor_temp(15.0)
        assert t_morning < t_afternoon

    def test_solar_radiation(self):
        pred = WeatherPredictor()
        assert pred.predict_solar_radiation(12.0) > 500  # Midday should have high solar
        assert pred.predict_solar_radiation(22.0) == 0    # Night should be zero

    def test_forecast(self):
        pred = WeatherPredictor()
        forecast = pred.forecast(10.0, horizon_hours=4)
        assert len(forecast) == 5  # Current + 4 ahead


class TestCarbonOptimizer:
    def test_low_carbon_pre_cool(self):
        optimizer = CarbonOptimizer()
        strategy = optimizer.evaluate_strategy(12.0, 190.0, 24.0, 50)
        assert strategy["carbon_zone"] == "GREEN"
        assert strategy["action"] == "PRE_COOL"

    def test_high_carbon_shed(self):
        optimizer = CarbonOptimizer()
        strategy = optimizer.evaluate_strategy(18.0, 520.0, 24.0, 30)
        assert strategy["carbon_zone"] == "RED"
        assert strategy["action"] == "SHED_LOAD"

    def test_carbon_forecast(self):
        optimizer = CarbonOptimizer()
        forecast = optimizer.get_carbon_forecast(10.0, horizon=6)
        assert len(forecast) == 7
        assert all("carbon_intensity_g_kwh" in f for f in forecast)
