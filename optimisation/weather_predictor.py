"""
Short-Term Weather Predictor Module.
Forecasts outdoor temperature and solar radiation for upcoming hours
using the diurnal sinusoidal model and trend extrapolation.
"""

import math
from typing import Dict, Any, List


class WeatherPredictor:
    """
    Short-term weather forecasting engine for building control optimization.
    Uses sinusoidal diurnal model consistent with the physics engine,
    with support for multi-hour lookahead predictions.
    """

    def __init__(self, t_min: float = 16.0, t_max: float = 33.0):
        self.t_min = t_min
        self.t_max = t_max
        self.recent_readings: List[Dict[str, Any]] = []

    def predict_outdoor_temp(self, hour: float) -> float:
        """
        Predicts outdoor temperature using sinusoidal diurnal model.
        Peak temp at 15:00, minimum at 05:00.
        """
        t_out = self.t_min + (self.t_max - self.t_min) * 0.5 * (
            1.0 + math.sin(math.pi * (hour - 9.0) / 12.0)
        )
        return round(t_out, 2)

    def predict_solar_radiation(self, hour: float) -> float:
        """Predicts solar radiation (W/m²) based on hour of day."""
        if 6.0 <= hour <= 19.0:
            return round(850.0 * math.sin(math.pi * (hour - 6.0) / 13.0), 1)
        return 0.0

    def predict_humidity(self, hour: float) -> float:
        """Predicts outdoor relative humidity (inversely correlated with temp)."""
        t_out = self.predict_outdoor_temp(hour)
        rh = max(30.0, min(80.0, 75.0 - (t_out - self.t_min) * 2.2))
        return round(rh, 1)

    def forecast(self, current_hour: float, horizon_hours: int = 4) -> List[Dict[str, Any]]:
        """
        Multi-hour weather forecast.
        Returns predicted temperature, solar, and humidity for each hour ahead.
        """
        predictions = []
        for offset in range(horizon_hours + 1):
            future_hour = (current_hour + offset) % 24.0
            predictions.append({
                "hour": round(future_hour, 1),
                "offset_hours": offset,
                "outdoor_temp_c": self.predict_outdoor_temp(future_hour),
                "solar_radiation_w_m2": self.predict_solar_radiation(future_hour),
                "humidity_pct": self.predict_humidity(future_hour),
                "cooling_load_trend": self._cooling_trend(future_hour)
            })
        return predictions

    def _cooling_trend(self, hour: float) -> str:
        """Classifies the expected cooling load trend for the hour."""
        t_out = self.predict_outdoor_temp(hour)
        solar = self.predict_solar_radiation(hour)

        if t_out > 30.0 and solar > 500:
            return "high"
        elif t_out > 25.0 and solar > 200:
            return "moderate"
        elif t_out < 20.0:
            return "low"
        return "moderate"

    def predict_pre_cool_window(self, current_hour: float) -> Dict[str, Any]:
        """
        Identifies optimal pre-cooling windows before peak heat.
        Returns start/end hours and expected temperature rise.
        """
        forecast = self.forecast(current_hour, horizon_hours=8)
        temps = [(f["hour"], f["outdoor_temp_c"]) for f in forecast]

        # Find the peak
        peak_hour, peak_temp = max(temps, key=lambda x: x[1])

        # Pre-cool window: 2-4 hours before peak
        pre_cool_start = max(6.0, peak_hour - 4.0)
        pre_cool_end = max(8.0, peak_hour - 1.0)

        return {
            "peak_hour": peak_hour,
            "peak_temp_c": peak_temp,
            "pre_cool_start": pre_cool_start,
            "pre_cool_end": pre_cool_end,
            "temp_rise_c": round(peak_temp - self.predict_outdoor_temp(current_hour), 1),
            "recommended": pre_cool_start <= current_hour <= pre_cool_end
        }

    def log_actual(self, hour: float, actual_temp: float):
        """Logs actual reading for model calibration."""
        self.recent_readings.append({"hour": hour, "actual_temp": actual_temp})
        # Keep last 48 readings
        if len(self.recent_readings) > 48:
            self.recent_readings = self.recent_readings[-48:]
