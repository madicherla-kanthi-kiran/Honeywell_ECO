"""
MCP Simulation Log Parser Tool.
Parses EnergyPlus runtime error logs (.eplusout.err) and provides
structured diagnostic reports via MCP interface.
"""

from typing import Dict, Any
from src.engine.idf_parser import IDFParser


class LogParserTool:
    """MCP tool for parsing and analyzing EnergyPlus simulation logs."""

    TOOL_DEFINITION = {
        "name": "parse_logs",
        "description": "Parses EnergyPlus runtime error logs (.eplusout.err) to detect warnings, "
                       "severe errors, fatal crashes, and setpoint out-of-bound notices.",
        "parameters": {
            "type": "object",
            "properties": {
                "err_filepath": {
                    "type": "string",
                    "description": "Path to the EnergyPlus .err log file"
                }
            },
            "required": ["err_filepath"]
        }
    }

    def execute(self, err_filepath: str = "./sim_output/eplusout.err") -> Dict[str, Any]:
        """Parses the error log and returns structured diagnostics."""
        log_data = IDFParser.extract_simulation_error_logs(err_filepath)

        # Add severity assessment
        if log_data.get("fatal_errors", 0) > 0:
            severity = "CRITICAL"
            recommendation = "Fatal error detected. Simulation crashed. Review IDF model."
        elif log_data.get("severe_errors", 0) > 0:
            severity = "HIGH"
            recommendation = "Severe errors may cause convergence issues. Check setpoints."
        elif log_data.get("warnings", 0) > 5:
            severity = "MODERATE"
            recommendation = "Multiple warnings. Review thermostat deadband and schedules."
        elif log_data.get("warnings", 0) > 0:
            severity = "LOW"
            recommendation = "Minor warnings. Simulation completed successfully."
        else:
            severity = "CLEAN"
            recommendation = "No issues detected. Simulation ran cleanly."

        return {
            "status": "SUCCESS",
            "diagnostics": log_data,
            "severity": severity,
            "recommendation": recommendation
        }
