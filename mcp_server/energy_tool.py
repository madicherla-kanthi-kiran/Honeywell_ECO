"""
MCP Energy Metering Tool.
Provides real-time and cumulative energy consumption data via MCP interface.
"""

from typing import Dict, Any, List


class EnergyTool:
    """MCP tool for reading power and energy consumption metrics."""

    TOOL_DEFINITION = {
        "name": "read_power",
        "description": "Reads current instantaneous power draw (kW), cumulative energy (kWh), "
                       "peak demand, and carbon emissions for both baseline and AI-controlled systems.",
        "parameters": {
            "type": "object",
            "properties": {
                "include_history": {
                    "type": "boolean",
                    "description": "If true, includes hourly power profile history"
                }
            }
        }
    }

    def __init__(self, simulator=None):
        self.simulator = simulator

    def execute(self, include_history: bool = False) -> Dict[str, Any]:
        """Reads current energy metrics from the simulator."""
        if not self.simulator or not self.simulator.history:
            return {"status": "NO_DATA", "message": "No simulation data available."}

        latest = self.simulator.history[-1]
        baseline = latest.get("baseline", {})
        ai = latest.get("ai", {})

        result = {
            "status": "SUCCESS",
            "current": {
                "hour": latest.get("hour", 0),
                "baseline_power_kw": baseline.get("power_kw", 0),
                "ai_power_kw": ai.get("power_kw", 0),
                "power_reduction_kw": round(
                    baseline.get("power_kw", 0) - ai.get("power_kw", 0), 2
                ),
            },
            "cumulative": {
                "baseline_kwh": baseline.get("cum_kwh", 0),
                "ai_kwh": ai.get("cum_kwh", 0),
                "kwh_saved": round(
                    baseline.get("cum_kwh", 0) - ai.get("cum_kwh", 0), 3
                ),
                "baseline_carbon_kg": baseline.get("cum_carbon_kg", 0),
                "ai_carbon_kg": ai.get("cum_carbon_kg", 0),
                "carbon_saved_kg": round(
                    baseline.get("cum_carbon_kg", 0) - ai.get("cum_carbon_kg", 0), 3
                )
            },
            "peak_demand": {
                "baseline_peak_kw": round(
                    max((s["baseline"]["power_kw"] for s in self.simulator.history), default=0), 2
                ),
                "ai_peak_kw": round(
                    max((s["ai"]["power_kw"] for s in self.simulator.history), default=0), 2
                )
            }
        }

        if include_history:
            result["hourly_profile"] = [
                {
                    "hour": s.get("hour", 0),
                    "baseline_kw": s["baseline"]["power_kw"],
                    "ai_kw": s["ai"]["power_kw"]
                }
                for s in self.simulator.history
            ]

        return result
