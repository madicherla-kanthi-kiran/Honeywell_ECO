"""
ASHRAE 55 Domain Physics & Rule-Augmented Optimization Engine.
Provides domain-specific ECM controls for peak shaving, pre-cooling, economizer, and IAQ purge.
"""

from typing import Dict, Any

class DomainPhysicsRules:
    """
    Physical domain rule engine for building thermal, energy, and comfort optimization.
    Used by the Cognitive LLM Agent as physical baseline heuristics and validation bounds.
    """

    @staticmethod
    def evaluate_optimal_ecm(telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """
        Calculates optimal ECM dynamic setpoints based on real-time telemetry:
        hour, outdoor weather, occupancy, carbon intensity, CO2 levels, and PMV.
        """
        outdoor = telemetry.get("outdoor", {})
        ai_state = telemetry.get("ai", {})
        hour = telemetry.get("hour", 12.0)
        occupants = telemetry.get("occupants", 0)

        t_out = outdoor.get("temp", 25.0)
        carbon_intensity = outdoor.get("carbon_intensity_g_kwh", 350.0)
        co2_ppm = ai_state.get("co2", 450.0)
        t_zone = ai_state.get("temp", 23.0)

        # Default occupied setpoints
        cooling_sp = 24.5
        heating_sp = 20.5
        vent_rate = 0.5
        economizer = False
        strategy_reason = "Standard occupied energy-efficient comfort control."

        # 1. Unoccupied Night Setback (20:00 - 06:00)
        if (hour >= 20.0 or hour < 6.0) or (occupants == 0 and (hour >= 19.0 or hour < 7.0)):
            cooling_sp = 27.5
            heating_sp = 17.5
            vent_rate = 0.15
            strategy_reason = "Unoccupied night setback active. Widened deadband and low fan speed."

        # 2. Economizer Free Cooling
        elif t_out < t_zone and t_zone > 23.0:
            cooling_sp = 24.0
            economizer = True
            vent_rate = 0.8
            strategy_reason = "Economizer active. Harnessing cool outdoor air for zero-energy cooling."

        # 3. Moderate Pre-Cooling during low grid carbon (10:00 - 13:00)
        elif carbon_intensity < 220.0 and 10.0 <= hour <= 13.0:
            cooling_sp = 23.5
            heating_sp = 20.0
            strategy_reason = "Low-carbon pre-cooling active. Storing thermal energy in building mass."

        # 4. Peak Demand & High Carbon Load Shedding (15:00 - 20:00)
        elif carbon_intensity > 420.0 or 15.0 <= hour <= 19.0:
            cooling_sp = 25.5  # Float setpoint up within PMV comfort limit (+0.45)
            heating_sp = 19.5
            vent_rate = 0.4
            strategy_reason = "Peak demand & carbon load shedding. Raised setpoint to shave peak kW."

        # 5. Indoor Air Quality (IAQ) CO2 Ventilation Flush
        if co2_ppm > 800.0 and occupants > 0:
            vent_rate = min(1.5, max(vent_rate, 1.0))
            strategy_reason += " | High indoor CO2 detected (>800 ppm). Increased fresh air ventilation rate."

        return {
            "cooling_setpoint": round(cooling_sp, 1),
            "heating_setpoint": round(heating_sp, 1),
            "ventilation_rate": round(vent_rate, 2),
            "economizer_active": economizer,
            "strategy_reason": strategy_reason
        }
