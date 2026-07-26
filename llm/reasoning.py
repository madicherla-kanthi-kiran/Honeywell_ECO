"""
LLM Reasoning Chains Module.
Structured reasoning for each decision type: comfort, carbon, peak demand, IAQ.
"""

from typing import Dict, Any, List


class ReasoningEngine:
    """
    Structured reasoning chains for multi-objective HVAC decision making.
    Each reasoning chain evaluates a specific objective and produces
    a recommendation with confidence score.
    """

    @staticmethod
    def reason_comfort(telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """Evaluates thermal comfort conditions and recommends adjustments."""
        ai = telemetry.get("ai", {})
        pmv = ai.get("pmv", 0.0)
        temp = ai.get("temp", 23.0)
        co2 = ai.get("co2", 450.0)

        if abs(pmv) <= 0.3:
            action = "MAINTAIN"
            adjustment = 0.0
            reason = f"Comfort optimal (PMV={pmv:+.2f}). No adjustment needed."
        elif pmv > 0.5:
            action = "COOL_MORE"
            adjustment = -min(1.5, (pmv - 0.3) * 2.0)
            reason = f"Zone too warm (PMV={pmv:+.2f}). Lower cooling SP by {abs(adjustment):.1f}°C."
        elif pmv < -0.5:
            action = "HEAT_MORE"
            adjustment = min(1.5, abs(pmv + 0.3) * 2.0)
            reason = f"Zone too cool (PMV={pmv:+.2f}). Raise heating SP by {adjustment:.1f}°C."
        else:
            action = "FINE_TUNE"
            adjustment = -0.5 if pmv > 0 else 0.5
            reason = f"Minor comfort deviation (PMV={pmv:+.2f}). Small adjustment."

        confidence = max(0.3, 1.0 - abs(pmv))

        return {
            "objective": "comfort",
            "action": action,
            "adjustment_c": round(adjustment, 1),
            "reason": reason,
            "confidence": round(confidence, 2),
            "co2_alert": co2 > 800
        }

    @staticmethod
    def reason_carbon(telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """Evaluates grid carbon intensity and recommends load shifting."""
        outdoor = telemetry.get("outdoor", {})
        carbon = outdoor.get("carbon_intensity_g_kwh", 350.0)
        hour = telemetry.get("hour", 12.0)

        if carbon < 220:
            action = "PRE_COOL"
            reason = f"Low carbon ({carbon:.0f} gCO2/kWh). Pre-cool now to avoid fossil peak later."
            sp_adjust = -1.0
        elif carbon > 450:
            action = "SHED_LOAD"
            reason = f"High carbon ({carbon:.0f} gCO2/kWh). Raise setpoint to reduce fossil demand."
            sp_adjust = 1.5
        elif carbon > 350:
            action = "MODERATE_SHED"
            reason = f"Moderate-high carbon ({carbon:.0f} gCO2/kWh). Slight setpoint raise."
            sp_adjust = 0.5
        else:
            action = "NORMAL"
            reason = f"Normal carbon ({carbon:.0f} gCO2/kWh). Standard operation."
            sp_adjust = 0.0

        return {
            "objective": "carbon",
            "action": action,
            "cooling_sp_adjustment": round(sp_adjust, 1),
            "reason": reason,
            "carbon_intensity": round(carbon, 1),
            "confidence": 0.8
        }

    @staticmethod
    def reason_peak_demand(telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """Evaluates peak demand conditions and recommends demand response."""
        ai = telemetry.get("ai", {})
        hour = telemetry.get("hour", 12.0)
        power_kw = ai.get("power_kw", 0.0)

        is_peak_hours = 16.0 <= hour <= 20.0
        is_high_power = power_kw > 30.0

        if is_peak_hours and is_high_power:
            action = "DEMAND_RESPONSE"
            reason = f"Peak hours ({hour:.0f}:00) with high demand ({power_kw:.1f} kW). Shed load."
            sp_adjust = 1.0
        elif is_peak_hours:
            action = "MODERATE_SHED"
            reason = f"Peak hours ({hour:.0f}:00). Moderate demand reduction."
            sp_adjust = 0.5
        elif is_high_power:
            action = "MONITOR"
            reason = f"High demand ({power_kw:.1f} kW) outside peak. Monitor closely."
            sp_adjust = 0.0
        else:
            action = "NORMAL"
            reason = "Normal demand conditions."
            sp_adjust = 0.0

        return {
            "objective": "peak_demand",
            "action": action,
            "cooling_sp_adjustment": round(sp_adjust, 1),
            "reason": reason,
            "is_peak_hours": is_peak_hours,
            "current_power_kw": round(power_kw, 1),
            "confidence": 0.85 if is_peak_hours else 0.6
        }

    @staticmethod
    def reason_iaq(telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """Evaluates indoor air quality (CO2) and recommends ventilation adjustments."""
        ai = telemetry.get("ai", {})
        co2 = ai.get("co2", 450.0)
        occupants = telemetry.get("occupants", 0)

        if co2 > 1000:
            action = "EMERGENCY_VENTILATE"
            vent_adjust = 0.8
            reason = f"Critical CO2 ({co2:.0f} ppm). Emergency ventilation increase."
        elif co2 > 800:
            action = "INCREASE_VENT"
            vent_adjust = 0.4
            reason = f"High CO2 ({co2:.0f} ppm). Increase fresh air ventilation."
        elif co2 > 600 and occupants > 30:
            action = "MODERATE_VENT"
            vent_adjust = 0.2
            reason = f"Rising CO2 ({co2:.0f} ppm) with high occupancy ({occupants}). Proactive ventilation."
        else:
            action = "MAINTAIN"
            vent_adjust = 0.0
            reason = f"IAQ acceptable (CO2={co2:.0f} ppm)."

        return {
            "objective": "iaq",
            "action": action,
            "ventilation_adjustment": round(vent_adjust, 2),
            "reason": reason,
            "co2_ppm": round(co2, 1),
            "occupants": occupants,
            "confidence": 0.9
        }

    def evaluate_all(self, telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """Runs all reasoning chains and produces a combined recommendation."""
        comfort = self.reason_comfort(telemetry)
        carbon = self.reason_carbon(telemetry)
        peak = self.reason_peak_demand(telemetry)
        iaq = self.reason_iaq(telemetry)

        # Combine adjustments with weighted priority
        ai = telemetry.get("ai", {})
        base_cool = ai.get("cooling_sp", 24.0)
        base_heat = ai.get("heating_sp", 21.0)
        base_vent = ai.get("vent_rate", 0.6)

        # Comfort has highest priority for setpoints
        cool_adjust = comfort["adjustment_c"] if comfort["action"] in ["COOL_MORE"] else 0
        # Carbon and peak adjustments are secondary
        cool_adjust += carbon["cooling_sp_adjustment"] * 0.5
        cool_adjust += peak["cooling_sp_adjustment"] * 0.3

        # IAQ drives ventilation
        vent_adjust = iaq["ventilation_adjustment"]

        final_cool = max(22.0, min(28.0, base_cool + cool_adjust))
        final_heat = max(17.5, min(22.0, base_heat))
        final_vent = max(0.15, min(1.5, base_vent + vent_adjust))

        # Deadband
        if final_cool < final_heat + 1.0:
            final_cool = final_heat + 1.5

        reasons = [r["reason"] for r in [comfort, carbon, peak, iaq] if r["action"] != "NORMAL" and r["action"] != "MAINTAIN"]

        return {
            "chains": {
                "comfort": comfort,
                "carbon": carbon,
                "peak_demand": peak,
                "iaq": iaq
            },
            "combined_ecm": {
                "cooling_setpoint": round(final_cool, 1),
                "heating_setpoint": round(final_heat, 1),
                "ventilation_rate": round(final_vent, 2),
                "economizer_active": telemetry.get("outdoor", {}).get("temp", 25) < ai.get("temp", 23),
                "strategy_reason": " | ".join(reasons) if reasons else "All systems nominal."
            }
        }
