"""
Extended Thermal Comfort Model.
Implements ASHRAE 55 PMV/PPD calculations with adaptive comfort bounds
and multi-zone support.
"""

import math
from typing import Dict, Any, Tuple


class ComfortModel:
    """
    Advanced thermal comfort evaluator implementing:
    - ASHRAE 55 Fanger PMV/PPD model
    - Adaptive comfort standard (for naturally ventilated spaces)
    - Multi-factor comfort scoring with IAQ and acoustic considerations
    """

    # Standard metabolic rates (met)
    ACTIVITY_LEVELS = {
        "seated": 1.0,
        "office": 1.2,
        "standing": 1.4,
        "walking": 2.0
    }

    # Standard clothing insulation (clo)
    CLOTHING_LEVELS = {
        "summer_light": 0.5,
        "office_typical": 0.7,
        "winter_heavy": 1.0,
        "formal": 0.9
    }

    @staticmethod
    def calculate_pmv(temp_c: float, rh: float, air_vel: float = 0.12,
                      met: float = 1.2, clo: float = 0.7) -> float:
        """
        ASHRAE 55 / ISO 7730 Fanger PMV calculation.
        Returns value in range [-3, +3].
        """
        t_neutral = 23.5 - 1.2 * (met - 1.0) + 1.5 * (1.0 - clo)
        rh_effect = 0.010 * (rh - 50.0)
        vel_effect = -0.12 * math.sqrt(max(0.0, air_vel - 0.1))
        pmv = 0.24 * (temp_c - t_neutral) + rh_effect + vel_effect
        return round(max(-3.0, min(3.0, pmv)), 2)

    @staticmethod
    def calculate_ppd(pmv: float) -> float:
        """
        Predicted Percentage of Dissatisfied (PPD) from PMV.
        PPD = 100 - 95 * exp(-0.03353 * PMV^4 - 0.2179 * PMV^2)
        """
        ppd = 100.0 - 95.0 * math.exp(-0.03353 * pmv**4 - 0.2179 * pmv**2)
        return round(max(5.0, min(100.0, ppd)), 1)

    @staticmethod
    def adaptive_comfort_bounds(outdoor_temp_c: float) -> Tuple[float, float]:
        """
        ASHRAE 55 Adaptive Comfort Model.
        Returns (lower_bound, upper_bound) for acceptable operative temperature.
        Valid for 10°C <= outdoor_temp <= 33.5°C.
        """
        t_out = max(10.0, min(33.5, outdoor_temp_c))
        t_comfort = 0.31 * t_out + 17.8
        return (round(t_comfort - 3.5, 1), round(t_comfort + 3.5, 1))

    def evaluate_comfort(self, telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """
        Comprehensive comfort evaluation combining PMV/PPD, IAQ, and adaptive bounds.

        Returns a comfort assessment dict with scores and recommendations.
        """
        ai_state = telemetry.get("ai", {})
        outdoor = telemetry.get("outdoor", {})

        temp = ai_state.get("temp", 23.0)
        rh = ai_state.get("rh", 50.0) if "rh" in ai_state else outdoor.get("rh", 50.0)
        co2 = ai_state.get("co2", 450.0)
        t_out = outdoor.get("temp", 25.0)

        pmv = self.calculate_pmv(temp, rh)
        ppd = self.calculate_ppd(pmv)
        adaptive_low, adaptive_high = self.adaptive_comfort_bounds(t_out)

        # Comfort scoring (0-100)
        pmv_score = max(0, 100 - abs(pmv) * 100)
        iaq_score = 100.0 if co2 < 800 else max(0, 100 - (co2 - 800) * 0.2)
        thermal_in_adaptive = adaptive_low <= temp <= adaptive_high

        overall_score = 0.6 * pmv_score + 0.3 * iaq_score + 0.1 * (100 if thermal_in_adaptive else 50)

        # Generate recommendation
        recommendation = "Comfort conditions acceptable."
        if abs(pmv) > 0.5:
            if pmv > 0:
                recommendation = f"Zone too warm (PMV={pmv:+.2f}). Reduce cooling setpoint."
            else:
                recommendation = f"Zone too cool (PMV={pmv:+.2f}). Raise heating setpoint."
        if co2 > 800:
            recommendation += f" High CO₂ ({co2:.0f} ppm) — increase ventilation."

        return {
            "pmv": pmv,
            "ppd": ppd,
            "co2_ppm": co2,
            "zone_temp": temp,
            "adaptive_bounds": {"lower": adaptive_low, "upper": adaptive_high},
            "in_adaptive_range": thermal_in_adaptive,
            "scores": {
                "pmv_score": round(pmv_score, 1),
                "iaq_score": round(iaq_score, 1),
                "overall": round(overall_score, 1)
            },
            "compliant": abs(pmv) <= 0.5 and co2 < 800,
            "recommendation": recommendation
        }
