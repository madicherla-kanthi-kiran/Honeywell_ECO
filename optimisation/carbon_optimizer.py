"""
Carbon-Aware Scheduling Optimizer.
Manages pre-cooling during low-carbon grid periods and load shedding
during high-carbon/high-price periods.
"""

import math
from typing import Dict, Any, List, Tuple


class CarbonOptimizer:
    """
    Carbon-intensity-aware HVAC scheduling optimizer.
    Shifts cooling load to low-carbon grid periods (solar peak)
    and sheds demand during high-carbon evening fossil peaks.
    """

    def __init__(self, low_threshold: float = 220.0, high_threshold: float = 450.0):
        self.low_threshold = low_threshold      # gCO2/kWh — pre-cool below this
        self.high_threshold = high_threshold     # gCO2/kWh — shed load above this

    @staticmethod
    def get_carbon_intensity(hour: float) -> float:
        """
        Returns grid carbon intensity (gCO2/kWh) for a given hour.
        Matches the physics engine profile.
        """
        if 10.0 <= hour <= 15.0:
            return 180.0 + 30.0 * math.sin(math.pi * (hour - 10.0) / 5.0)
        elif 17.0 <= hour <= 21.0:
            return 520.0 + 80.0 * math.sin(math.pi * (hour - 17.0) / 4.0)
        else:
            return 380.0 + 40.0 * math.cos(math.pi * hour / 12.0)

    def get_carbon_forecast(self, current_hour: float, horizon: int = 8) -> List[Dict[str, Any]]:
        """Forecasts carbon intensity for the next N hours."""
        forecast = []
        for offset in range(horizon + 1):
            h = (current_hour + offset) % 24.0
            intensity = self.get_carbon_intensity(h)
            forecast.append({
                "hour": round(h, 1),
                "carbon_intensity_g_kwh": round(intensity, 1),
                "zone": self._classify_zone(intensity),
                "action": self._recommended_action(intensity)
            })
        return forecast

    def _classify_zone(self, intensity: float) -> str:
        """Classifies carbon intensity into zones."""
        if intensity < self.low_threshold:
            return "GREEN"      # Low carbon — pre-cool aggressively
        elif intensity < self.high_threshold:
            return "YELLOW"     # Moderate — normal operation
        else:
            return "RED"        # High carbon — shed load

    def _recommended_action(self, intensity: float) -> str:
        """Returns the recommended control action for a carbon intensity level."""
        if intensity < self.low_threshold:
            return "PRE_COOL"
        elif intensity > self.high_threshold:
            return "SHED_LOAD"
        return "NORMAL"

    def evaluate_strategy(self, current_hour: float,
                          current_carbon: float,
                          current_zone_temp: float,
                          occupancy: int) -> Dict[str, Any]:
        """
        Evaluates the optimal carbon-aware HVAC strategy based on
        current conditions and carbon intensity forecast.
        """
        zone = self._classify_zone(current_carbon)
        forecast = self.get_carbon_forecast(current_hour, horizon=4)

        # Check if upcoming hours have lower carbon (should pre-cool now or wait?)
        future_carbons = [f["carbon_intensity_g_kwh"] for f in forecast[1:]]
        current_is_lowest = all(current_carbon <= fc for fc in future_carbons) if future_carbons else False

        strategy = {
            "current_carbon": round(current_carbon, 1),
            "carbon_zone": zone,
            "forecast": forecast
        }

        if zone == "GREEN":
            # Pre-cool: lower cooling setpoint to store thermal energy
            strategy.update({
                "action": "PRE_COOL",
                "cooling_setpoint_adjustment": -1.0,  # Lower by 1°C
                "strategy_reason": (
                    f"Low grid carbon ({current_carbon:.0f} gCO2/kWh). "
                    "Pre-cooling to store thermal energy before evening peak."
                ),
                "recommended_cooling_sp": 23.0
            })

        elif zone == "RED":
            # Shed load: raise cooling setpoint within comfort limits
            sp_raise = min(2.0, 0.5 * (current_carbon - self.high_threshold) / 100.0)
            strategy.update({
                "action": "SHED_LOAD",
                "cooling_setpoint_adjustment": sp_raise,
                "strategy_reason": (
                    f"High grid carbon ({current_carbon:.0f} gCO2/kWh). "
                    f"Raising setpoint by {sp_raise:.1f}°C to shed fossil load."
                ),
                "recommended_cooling_sp": min(26.0, 24.0 + sp_raise)
            })

        else:
            # Normal operation
            strategy.update({
                "action": "NORMAL",
                "cooling_setpoint_adjustment": 0.0,
                "strategy_reason": f"Moderate carbon ({current_carbon:.0f} gCO2/kWh). Normal operation.",
                "recommended_cooling_sp": 24.5
            })

        # Calculate estimated carbon savings from pre-cooling
        if zone == "GREEN" and future_carbons:
            avg_future_carbon = sum(future_carbons) / len(future_carbons)
            strategy["estimated_carbon_shift_g_kwh"] = round(avg_future_carbon - current_carbon, 1)

        return strategy

    def calculate_daily_carbon_savings(self, baseline_kwh_profile: List[float],
                                       ai_kwh_profile: List[float]) -> Dict[str, Any]:
        """
        Calculates total carbon savings by comparing baseline vs AI
        hourly energy profiles weighted by hourly carbon intensity.
        """
        baseline_carbon = 0.0
        ai_carbon = 0.0

        for hour in range(min(24, len(baseline_kwh_profile))):
            intensity = self.get_carbon_intensity(float(hour))
            baseline_carbon += baseline_kwh_profile[hour] * intensity / 1000.0
            if hour < len(ai_kwh_profile):
                ai_carbon += ai_kwh_profile[hour] * intensity / 1000.0

        saved = baseline_carbon - ai_carbon
        pct = (saved / max(0.001, baseline_carbon)) * 100.0

        return {
            "baseline_carbon_kg": round(baseline_carbon, 2),
            "ai_carbon_kg": round(ai_carbon, 2),
            "carbon_saved_kg": round(saved, 2),
            "carbon_savings_percent": round(pct, 1)
        }
