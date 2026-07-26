"""
MCP IDF Modification Tool.
Provides setpoint injection and IDF file modification via MCP interface.
"""

from typing import Dict, Any
from src.engine.idf_parser import IDFParser


class ModifyIDFTool:
    """MCP tool for modifying EnergyPlus IDF building model setpoints."""

    TOOL_DEFINITION = {
        "name": "modify_setpoint",
        "description": "Modifies HVAC setpoints (cooling, heating) in the EnergyPlus IDF file. "
                       "Validates safety bounds and deadband constraints before injection.",
        "parameters": {
            "type": "object",
            "properties": {
                "cooling_setpoint": {
                    "type": "number",
                    "description": "Target cooling setpoint °C (22.0 - 28.0)"
                },
                "heating_setpoint": {
                    "type": "number",
                    "description": "Target heating setpoint °C (17.5 - 22.0)"
                },
                "output_idf_path": {
                    "type": "string",
                    "description": "Path to write the modified IDF file"
                }
            },
            "required": ["cooling_setpoint", "heating_setpoint"]
        }
    }

    def __init__(self, idf_path: str = "models/baseline_building.idf"):
        self.parser = IDFParser(idf_path)

    def execute(self, cooling_setpoint: float, heating_setpoint: float,
                output_idf_path: str = "models/ai_optimized_building.idf") -> Dict[str, Any]:
        """Validates and injects setpoints into the IDF file."""

        # Safety bounds
        cool_sp = max(22.0, min(28.0, cooling_setpoint))
        heat_sp = max(17.5, min(22.0, heating_setpoint))

        # Deadband enforcement
        corrections = []
        if cool_sp < heat_sp + 1.5:
            cool_sp = heat_sp + 1.5
            corrections.append(f"Deadband enforced: Cooling SP raised to {cool_sp}°C")

        success = self.parser.inject_dynamic_setpoints(
            output_path=output_idf_path,
            heating_setpoint=heat_sp,
            cooling_setpoint=cool_sp
        )

        return {
            "status": "INJECTED" if success else "FAILED",
            "original_request": {
                "cooling_setpoint": cooling_setpoint,
                "heating_setpoint": heating_setpoint
            },
            "applied": {
                "cooling_setpoint": cool_sp,
                "heating_setpoint": heat_sp,
                "output_idf": output_idf_path
            },
            "corrections": corrections
        }
