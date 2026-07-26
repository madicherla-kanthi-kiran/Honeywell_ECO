"""
LLM Multi-Step Planner Module.
Implements lookahead planning by analyzing current state,
predicting future conditions, and formulating proactive strategies.
"""

from typing import Dict, Any, List
from optimisation.weather_predictor import WeatherPredictor
from optimisation.occupancy_predictor import OccupancyPredictor
from optimisation.carbon_optimizer import CarbonOptimizer


class Planner:
    """
    Multi-step strategic planner for proactive HVAC control.
    Looks ahead N hours to identify upcoming challenges and
    formulate anticipatory control strategies.
    """

    def __init__(self, lookahead_hours: int = 4):
        self.lookahead_hours = lookahead_hours
        self.weather = WeatherPredictor()
        self.occupancy = OccupancyPredictor()
        self.carbon = CarbonOptimizer()

    def plan(self, telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """
        Creates a multi-step plan based on current state and forecasts.

        Returns:
            Plan dict with forecast, identified challenges, and recommended strategies.
        """
        hour = telemetry.get("hour", 12.0)

        # Gather forecasts
        weather_forecast = self.weather.forecast(hour, self.lookahead_hours)
        occupancy_forecast = self.occupancy.predict_next_hours(hour, self.lookahead_hours)
        carbon_forecast = self.carbon.get_carbon_forecast(hour, self.lookahead_hours)
        pre_cool_window = self.weather.predict_pre_cool_window(hour)

        # Identify upcoming challenges
        challenges = self._identify_challenges(
            weather_forecast, occupancy_forecast, carbon_forecast, hour
        )

        # Formulate proactive strategies
        strategies = self._formulate_strategies(challenges, telemetry, pre_cool_window)

        return {
            "current_hour": hour,
            "lookahead_hours": self.lookahead_hours,
            "forecasts": {
                "weather": weather_forecast,
                "occupancy": occupancy_forecast,
                "carbon": carbon_forecast,
                "pre_cool_window": pre_cool_window
            },
            "challenges": challenges,
            "strategies": strategies,
            "priority_action": strategies[0] if strategies else None
        }

    def _identify_challenges(
        self,
        weather: List[Dict], occupancy: List[Dict],
        carbon: List[Dict], current_hour: float
    ) -> List[Dict[str, Any]]:
        """Identifies upcoming operational challenges from forecasts."""
        challenges = []

        # Check for temperature spike
        temps = [w["outdoor_temp_c"] for w in weather]
        if any(t > 32.0 for t in temps):
            peak_temp = max(temps)
            peak_idx = temps.index(peak_temp)
            challenges.append({
                "type": "HEAT_WAVE",
                "severity": "HIGH",
                "hours_ahead": peak_idx,
                "detail": f"Outdoor temp will reach {peak_temp:.1f}°C in {peak_idx}h"
            })

        # Check for high carbon period
        for cf in carbon:
            if cf["zone"] == "RED":
                challenges.append({
                    "type": "HIGH_CARBON",
                    "severity": "MODERATE",
                    "hour": cf["hour"],
                    "detail": f"Carbon intensity {cf['carbon_intensity_g_kwh']} gCO2/kWh at hour {cf['hour']}"
                })
                break

        # Check for occupancy ramp-up
        occ_direction = self.occupancy.predict_ramp_direction(current_hour)
        if occ_direction == "ramping_up":
            challenges.append({
                "type": "OCCUPANCY_RAMP",
                "severity": "LOW",
                "detail": "Occupancy ramping up — prepare for increased internal gains and CO2"
            })

        return challenges

    def _formulate_strategies(
        self, challenges: List[Dict], telemetry: Dict[str, Any],
        pre_cool_window: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Formulates proactive strategies based on identified challenges."""
        strategies = []

        # Pre-cooling strategy
        if pre_cool_window.get("recommended"):
            strategies.append({
                "name": "PROACTIVE_PRE_COOL",
                "priority": 1,
                "action": {
                    "cooling_setpoint": 23.0,
                    "strategy_reason": (
                        f"Pre-cooling before peak at hour {pre_cool_window['peak_hour']:.0f} "
                        f"({pre_cool_window['peak_temp_c']:.1f}°C). "
                        f"Storing {pre_cool_window['temp_rise_c']:.1f}°C of thermal energy."
                    )
                }
            })

        for challenge in challenges:
            if challenge["type"] == "HEAT_WAVE":
                strategies.append({
                    "name": "HEAT_WAVE_PREPARATION",
                    "priority": 2,
                    "action": {
                        "cooling_setpoint": 23.5,
                        "ventilation_rate": 0.5,
                        "strategy_reason": f"Preparing for {challenge['detail']}. Pre-cooling active."
                    }
                })
            elif challenge["type"] == "HIGH_CARBON":
                strategies.append({
                    "name": "CARBON_AVOIDANCE",
                    "priority": 3,
                    "action": {
                        "cooling_setpoint": 25.5,
                        "strategy_reason": f"Upcoming {challenge['detail']}. Shifting load to current low-carbon window."
                    }
                })

        # Sort by priority
        strategies.sort(key=lambda s: s["priority"])
        return strategies
