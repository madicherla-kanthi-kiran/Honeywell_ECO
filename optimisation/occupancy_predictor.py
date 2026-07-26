"""
Occupancy Predictor Module.
Predicts future occupancy levels based on time-of-day patterns,
historical profiles, and day-type classification.
"""

import math
from typing import Dict, Any, List, Optional


class OccupancyPredictor:
    """
    Time-series occupancy predictor for commercial office buildings.
    Uses parametric occupancy profiles based on day-type (weekday/weekend)
    and historical patterns to forecast occupancy for upcoming hours.
    """

    # Standard weekday office occupancy profile (50-person office)
    WEEKDAY_PROFILE = {
        0: 2, 1: 2, 2: 2, 3: 2, 4: 2, 5: 2,
        6: 3, 7: 8, 8: 18, 9: 32, 10: 42, 11: 48,
        12: 35, 13: 50, 14: 50, 15: 50, 16: 45,
        17: 30, 18: 12, 19: 4, 20: 2, 21: 2, 22: 2, 23: 2
    }

    WEEKEND_PROFILE = {h: 2 for h in range(24)}

    def __init__(self, max_occupancy: int = 50):
        self.max_occupancy = max_occupancy
        self.history: List[Dict[str, Any]] = []

    def predict_current(self, hour: float, is_weekend: bool = False) -> int:
        """Predicts current occupancy based on hour and day type."""
        profile = self.WEEKEND_PROFILE if is_weekend else self.WEEKDAY_PROFILE
        hour_int = int(hour) % 24

        # Interpolate between hours for sub-hourly precision
        frac = hour - int(hour)
        current = profile.get(hour_int, 2)
        next_hour = profile.get((hour_int + 1) % 24, 2)

        predicted = int(current + frac * (next_hour - current))
        return max(0, min(self.max_occupancy, predicted))

    def predict_next_hours(self, current_hour: float, horizon_hours: int = 4,
                           is_weekend: bool = False) -> List[Dict[str, Any]]:
        """
        Forecasts occupancy for the next N hours.
        Returns list of (hour, predicted_occupancy) dicts.
        """
        predictions = []
        for offset in range(horizon_hours):
            future_hour = (current_hour + offset) % 24.0
            count = self.predict_current(future_hour, is_weekend)
            predictions.append({
                "hour": round(future_hour, 1),
                "predicted_occupancy": count,
                "fraction": round(count / self.max_occupancy, 2),
                "is_occupied": count > 5
            })
        return predictions

    def is_occupied_period(self, hour: float, is_weekend: bool = False) -> bool:
        """Returns True if the hour falls within occupied office hours."""
        if is_weekend:
            return False
        return 7.5 <= hour <= 18.5

    def predict_ramp_direction(self, current_hour: float, is_weekend: bool = False) -> str:
        """Predicts whether occupancy is ramping up, down, or stable."""
        if is_weekend:
            return "stable"

        current = self.predict_current(current_hour, is_weekend)
        future = self.predict_current(current_hour + 1.0, is_weekend)

        diff = future - current
        if diff > 5:
            return "ramping_up"
        elif diff < -5:
            return "ramping_down"
        return "stable"

    def log_actual(self, hour: float, actual_count: int):
        """Logs actual occupancy for model calibration."""
        self.history.append({"hour": hour, "actual": actual_count})
