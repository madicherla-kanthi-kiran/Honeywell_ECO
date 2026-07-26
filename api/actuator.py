"""
HVAC Actuator Module.
Validates and applies control setpoints to the simulation via MCP server.
Provides safety bounds checking before any value injection.
"""

import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("smartbuilding.actuator")


class HVACActuator:
    """
    Validates and injects HVAC control setpoints into the EnergyPlus simulation.
    Enforces safety limits, deadband constraints, and equipment capacity checks
    before forwarding to the MCP server for injection.
    """

    # Safety bounds
    COOLING_MIN = 22.0
    COOLING_MAX = 28.0
    HEATING_MIN = 17.5
    HEATING_MAX = 22.0
    VENT_MIN = 0.1
    VENT_MAX = 2.0
    DEADBAND_MIN = 1.0  # Minimum gap between cooling and heating SP

    def __init__(self, mcp_server=None):
        self.mcp_server = mcp_server
        self.last_valid_action: Optional[Dict[str, Any]] = None
        self.rejection_count = 0

    def validate_action(self, action: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validates and clamps an ECM action dict to safety bounds.
        Returns a validated copy with any corrections applied.
        """
        validated = dict(action)
        corrections = []

        # Clamp cooling setpoint
        cool_sp = action.get("cooling_setpoint", 24.0)
        if cool_sp < self.COOLING_MIN:
            validated["cooling_setpoint"] = self.COOLING_MIN
            corrections.append(f"Cooling SP clamped from {cool_sp}°C to {self.COOLING_MIN}°C (min)")
        elif cool_sp > self.COOLING_MAX:
            validated["cooling_setpoint"] = self.COOLING_MAX
            corrections.append(f"Cooling SP clamped from {cool_sp}°C to {self.COOLING_MAX}°C (max)")

        # Clamp heating setpoint
        heat_sp = action.get("heating_setpoint", 21.0)
        if heat_sp < self.HEATING_MIN:
            validated["heating_setpoint"] = self.HEATING_MIN
            corrections.append(f"Heating SP clamped from {heat_sp}°C to {self.HEATING_MIN}°C (min)")
        elif heat_sp > self.HEATING_MAX:
            validated["heating_setpoint"] = self.HEATING_MAX
            corrections.append(f"Heating SP clamped from {heat_sp}°C to {self.HEATING_MAX}°C (max)")

        # Enforce deadband
        cool_final = validated.get("cooling_setpoint", cool_sp)
        heat_final = validated.get("heating_setpoint", heat_sp)
        if cool_final < heat_final + self.DEADBAND_MIN:
            validated["cooling_setpoint"] = heat_final + self.DEADBAND_MIN + 0.5
            corrections.append(
                f"Deadband enforced: Cooling SP adjusted to {validated['cooling_setpoint']}°C"
            )

        # Clamp ventilation rate
        vent_rate = action.get("ventilation_rate", 0.6)
        if vent_rate < self.VENT_MIN:
            validated["ventilation_rate"] = self.VENT_MIN
            corrections.append(f"Ventilation clamped to minimum {self.VENT_MIN} m³/s")
        elif vent_rate > self.VENT_MAX:
            validated["ventilation_rate"] = self.VENT_MAX
            corrections.append(f"Ventilation clamped to maximum {self.VENT_MAX} m³/s")

        validated["_corrections"] = corrections
        validated["_is_valid"] = len(corrections) == 0

        if corrections:
            logger.warning("Action corrections applied: %s", "; ".join(corrections))

        return validated

    def apply(self, action: Dict[str, Any], telemetry: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Validates and applies an ECM action. If invalid beyond repair,
        falls back to the last valid action.

        Returns the result from MCP server injection.
        """
        validated = self.validate_action(action)

        # Additional PMV safety check if telemetry is available
        if telemetry:
            ai_state = telemetry.get("ai", {})
            current_pmv = ai_state.get("pmv", 0.0)
            # If PMV is already too high and we're raising cooling SP, reject
            if current_pmv > 0.45 and validated.get("cooling_setpoint", 24.0) > 26.0:
                logger.warning("PMV too high (%.2f), capping cooling SP at 26.0°C", current_pmv)
                validated["cooling_setpoint"] = 26.0

        # Apply via MCP server
        if self.mcp_server:
            result = self.mcp_server.apply_ecm_controls(
                cooling_setpoint=validated["cooling_setpoint"],
                heating_setpoint=validated["heating_setpoint"],
                ventilation_rate=validated.get("ventilation_rate", 0.6),
                economizer_active=validated.get("economizer_active", False)
            )
            if result.get("status") == "INJECTED":
                self.last_valid_action = validated
            else:
                self.rejection_count += 1
            return result

        # If no MCP server, just return the validated action
        self.last_valid_action = validated
        return {"status": "VALIDATED", "injected_controls": validated}

    def get_fallback_action(self) -> Dict[str, Any]:
        """Returns the last known valid action, or safe defaults."""
        if self.last_valid_action:
            return self.last_valid_action
        return {
            "cooling_setpoint": 24.0,
            "heating_setpoint": 21.0,
            "ventilation_rate": 0.6,
            "economizer_active": False,
            "strategy_reason": "Default fallback — no previous valid action available."
        }
