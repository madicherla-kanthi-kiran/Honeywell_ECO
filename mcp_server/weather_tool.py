"""
MCP Weather Data Tool.
Provides weather data access for the LLM agent via MCP tool interface.
Supports current conditions and multi-hour forecasts.
"""

from typing import Dict, Any
from optimisation.weather_predictor import WeatherPredictor


class WeatherTool:
    """MCP tool for reading current and forecast weather conditions."""

    TOOL_DEFINITION = {
        "name": "read_weather",
        "description": "Reads current outdoor weather conditions and forecasts temperature, "
                       "solar radiation, and humidity for the next N hours.",
        "parameters": {
            "type": "object",
            "properties": {
                "current_hour": {
                    "type": "number",
                    "description": "Current simulation hour (0-24)"
                },
                "forecast_hours": {
                    "type": "integer",
                    "description": "Number of hours to forecast ahead (default 4)"
                }
            },
            "required": ["current_hour"]
        }
    }

    def __init__(self):
        self.predictor = WeatherPredictor()

    def execute(self, current_hour: float, forecast_hours: int = 4) -> Dict[str, Any]:
        """Reads current weather and generates forecast."""
        current = {
            "outdoor_temp_c": self.predictor.predict_outdoor_temp(current_hour),
            "solar_radiation_w_m2": self.predictor.predict_solar_radiation(current_hour),
            "humidity_pct": self.predictor.predict_humidity(current_hour)
        }

        forecast = self.predictor.forecast(current_hour, forecast_hours)
        pre_cool = self.predictor.predict_pre_cool_window(current_hour)

        return {
            "status": "SUCCESS",
            "current_hour": current_hour,
            "current_conditions": current,
            "forecast": forecast,
            "pre_cooling_window": pre_cool
        }
