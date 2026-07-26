"""
MCP Pre-Injection Validation Tool.
Validates proposed control actions against safety bounds, HVAC capacity,
PMV comfort limits, and equipment constraints before injection.
"""

from typing import Dict, Any
from optimisation.comfort_model import ComfortModel


class ValidationTool:
    """MCP tool for validating proposed ECM control actions before injection."""

    TOOL_DEFINITION = {
        "name": "validate_action",
        "description": "Validates a proposed HVAC control action against safety bounds, "
                       "equipment capacity, PMV comfort limits, and deadband constraints. "
                       "Returns validation result with corrections if needed.",
        "parameters": {
            "type": "object",
            "properties": {
                "cooling_setpoint": {
                    "type": "number",
                    "description": "Proposed cooling setpoint °C"
                },
                "heating_setpoint": {
                    "type": "number",
                    "description": "Proposed heating setpoint °C"
                },
                "ventilation_rate": {
                    "type": "number",
                    "description": "Proposed ventilation rate m³/s"
                },
                "current_zone_temp": {
                    "type": "number",
                    "description": "Current zone temperature °C"
                },
                "current_pmv": {
                    "type": "number",
                    "description": "Current PMV comfort index"
                },
                "occupancy": {
                    "type": "integer",
                    "description": "Current number of occupants"
                }
            },
            "required": ["cooling_setpoint", "heating_setpoint"]
        }
    }

    # Equipment limits
    MAX_COOLING_CAPACITY_KW = 85.0
    MAX_HEATING_CAPACITY_KW = 65.0
    MAX_VENT_RATE = 2.0

    def __init__(self):
        self.comfort_model = ComfortModel()

    def execute(self, cooling_setpoint: float, heating_setpoint: float,
                ventilation_rate: float = 0.6, current_zone_temp: float = 23.0,
                current_pmv: float = 0.0, occupancy: int = 25) -> Dict[str, Any]:
        """Validates the proposed control action."""
        issues = []
        corrections = {}

        # 1. Temperature bounds
        if cooling_setpoint < 22.0:
            issues.append(f"Cooling SP {cooling_setpoint}°C below minimum 22.0°C")
            corrections["cooling_setpoint"] = 22.0
        elif cooling_setpoint > 28.0:
            issues.append(f"Cooling SP {cooling_setpoint}°C above maximum 28.0°C")
            corrections["cooling_setpoint"] = 28.0

        if heating_setpoint < 17.5:
            issues.append(f"Heating SP {heating_setpoint}°C below minimum 17.5°C")
            corrections["heating_setpoint"] = 17.5
        elif heating_setpoint > 22.0:
            issues.append(f"Heating SP {heating_setpoint}°C above maximum 22.0°C")
            corrections["heating_setpoint"] = 22.0

        # 2. Deadband check
        effective_cool = corrections.get("cooling_setpoint", cooling_setpoint)
        effective_heat = corrections.get("heating_setpoint", heating_setpoint)
        if effective_cool < effective_heat + 1.0:
            issues.append(
                f"Deadband violation: Cooling ({effective_cool}°C) too close to "
                f"Heating ({effective_heat}°C). Minimum gap: 1.0°C"
            )
            corrections["cooling_setpoint"] = effective_heat + 1.5

        # 3. PMV prediction
        estimated_temp = min(
            corrections.get("cooling_setpoint", cooling_setpoint),
            max(corrections.get("heating_setpoint", heating_setpoint), current_zone_temp)
        )
        predicted_pmv = self.comfort_model.calculate_pmv(estimated_temp, 50.0)
        if abs(predicted_pmv) > 0.5:
            issues.append(
                f"Predicted PMV {predicted_pmv:+.2f} outside comfort bounds [-0.5, +0.5]"
            )

        # 4. Ventilation bounds
        if ventilation_rate < 0.1:
            issues.append(f"Ventilation rate {ventilation_rate} m³/s too low")
            corrections["ventilation_rate"] = 0.15
        elif ventilation_rate > self.MAX_VENT_RATE:
            issues.append(f"Ventilation rate {ventilation_rate} m³/s exceeds capacity")
            corrections["ventilation_rate"] = self.MAX_VENT_RATE

        # 5. Occupied hours ventilation minimum
        if occupancy > 5 and ventilation_rate < 0.3:
            issues.append(
                f"Insufficient ventilation ({ventilation_rate} m³/s) for "
                f"{occupancy} occupants. Minimum: 0.3 m³/s"
            )
            corrections["ventilation_rate"] = max(0.3, ventilation_rate)

        is_valid = len(issues) == 0

        return {
            "status": "VALID" if is_valid else "CORRECTED",
            "is_valid": is_valid,
            "issues": issues,
            "corrections": corrections,
            "predicted_pmv": predicted_pmv,
            "original": {
                "cooling_setpoint": cooling_setpoint,
                "heating_setpoint": heating_setpoint,
                "ventilation_rate": ventilation_rate
            },
            "validated": {
                "cooling_setpoint": corrections.get("cooling_setpoint", cooling_setpoint),
                "heating_setpoint": corrections.get("heating_setpoint", heating_setpoint),
                "ventilation_rate": corrections.get("ventilation_rate", ventilation_rate)
            }
        }
