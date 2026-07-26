"""
Standardized Model Context Protocol (MCP) Server for Smart Building Closed-Loop Control.
Exposes JSON-RPC 2.0 compliant tool endpoints for EnergyPlus simulation interaction,
IDF parsing, forward setpoint control injection, and runtime log diagnostics.

Integrates all MCP tools: weather, energy, IDF modification, log parsing, validation,
and the core simulation streaming and ECM injection tools.
"""

import json
from typing import Dict, Any, List, Optional
from ..engine.idf_parser import IDFParser
from ..engine.physics_simulator import BuildingPhysicsEngine


class BuildingMCPServer:
    """
    MCP Server implementing standardized tools for Building Energy Management.
    Enables LLMs to inspect building models, stream telemetry, inject forward controls,
    and self-correct based on log error parsing.
    """

    def __init__(self, idf_path: str = "models/baseline_building.idf"):
        self.idf_path = idf_path
        self.parser = IDFParser(idf_path)
        self.simulator = BuildingPhysicsEngine()
        self.last_ai_controls: Dict[str, Any] = {
            "cooling_setpoint": 24.0,
            "heating_setpoint": 21.0,
            "ventilation_rate": 0.6,
            "economizer_active": False
        }

        # Lazy-loaded auxiliary tools
        self._weather_tool = None
        self._energy_tool = None
        self._modify_idf_tool = None
        self._log_parser_tool = None
        self._validation_tool = None

    def _get_weather_tool(self):
        if self._weather_tool is None:
            from mcp_server.weather_tool import WeatherTool
            self._weather_tool = WeatherTool()
        return self._weather_tool

    def _get_energy_tool(self):
        if self._energy_tool is None:
            from mcp_server.energy_tool import EnergyTool
            self._energy_tool = EnergyTool(simulator=self.simulator)
        return self._energy_tool

    def _get_modify_idf_tool(self):
        if self._modify_idf_tool is None:
            from mcp_server.modify_idf_tool import ModifyIDFTool
            self._modify_idf_tool = ModifyIDFTool(self.idf_path)
        return self._modify_idf_tool

    def _get_log_parser_tool(self):
        if self._log_parser_tool is None:
            from mcp_server.log_parser import LogParserTool
            self._log_parser_tool = LogParserTool()
        return self._log_parser_tool

    def _get_validation_tool(self):
        if self._validation_tool is None:
            from mcp_server.validation_tool import ValidationTool
            self._validation_tool = ValidationTool()
        return self._validation_tool

    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Returns JSON schema definitions of all exposed MCP tools."""
        return [
            {
                "name": "parse_idf_file",
                "description": "Parses EnergyPlus .idf building model file and extracts zones, setpoint schedules, and equipment parameters.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "idf_path": {"type": "string", "description": "Path to target EnergyPlus .idf file"}
                    },
                    "required": ["idf_path"]
                }
            },
            {
                "name": "stream_simulation_step",
                "description": "Streams real-time simulation step telemetry (Zone Temp, PMV, IAQ CO2 ppm, kWh, Carbon Intensity, Outdoor Weather).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "minutes_delta": {"type": "number", "description": "Simulation time step in minutes (default 15.0)"},
                        "ai_controls": {"type": "object", "description": "Dynamic ECM setpoint overrides"}
                    }
                }
            },
            {
                "name": "apply_ecm_controls",
                "description": "Calculates and forward-injects Energy Conservation Measures (ECMs) and dynamic setpoints into EnergyPlus IDF.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "output_idf_path": {"type": "string", "description": "Output path for modified IDF file"},
                        "cooling_setpoint": {"type": "number", "description": "Target cooling setpoint °C (e.g. 23.0 - 26.0)"},
                        "heating_setpoint": {"type": "number", "description": "Target heating setpoint °C (e.g. 19.0 - 21.5)"},
                        "ventilation_rate": {"type": "number", "description": "Fresh air ventilation rate m3/s"},
                        "economizer_active": {"type": "boolean", "description": "Enable outdoor air free cooling economizer"}
                    },
                    "required": ["cooling_setpoint", "heating_setpoint"]
                }
            },
            {
                "name": "extract_simulation_logs",
                "description": "Parses EnergyPlus runtime error logs (.eplusout.err) to detect warnings, severe errors, or out-of-bound variables.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "err_filepath": {"type": "string", "description": "Path to EnergyPlus .err log file"}
                    },
                    "required": ["err_filepath"]
                }
            },
            {
                "name": "evaluate_savings_metrics",
                "description": "Calculates quantitative savings metrics comparing Baseline vs AI closed-loop control (% kWh saved, % carbon reduced, peak kW shaved, PMV comfort compliance).",
                "parameters": {"type": "object", "properties": {}}
            },
            # --- New tools ---
            {
                "name": "read_weather",
                "description": "Reads current outdoor weather conditions and forecasts temperature, solar radiation, and humidity for the next N hours.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "current_hour": {"type": "number", "description": "Current simulation hour (0-24)"},
                        "forecast_hours": {"type": "integer", "description": "Number of hours to forecast ahead (default 4)"}
                    },
                    "required": ["current_hour"]
                }
            },
            {
                "name": "read_power",
                "description": "Reads current instantaneous power draw (kW), cumulative energy (kWh), peak demand, and carbon emissions.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "include_history": {"type": "boolean", "description": "Include hourly power profile history"}
                    }
                }
            },
            {
                "name": "modify_setpoint",
                "description": "Modifies HVAC setpoints in the EnergyPlus IDF file with safety validation.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "cooling_setpoint": {"type": "number", "description": "Target cooling setpoint °C"},
                        "heating_setpoint": {"type": "number", "description": "Target heating setpoint °C"},
                        "output_idf_path": {"type": "string", "description": "Output IDF path"}
                    },
                    "required": ["cooling_setpoint", "heating_setpoint"]
                }
            },
            {
                "name": "parse_logs",
                "description": "Parses EnergyPlus runtime logs with severity classification and recommendations.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "err_filepath": {"type": "string", "description": "Path to .err log file"}
                    },
                    "required": ["err_filepath"]
                }
            },
            {
                "name": "validate_action",
                "description": "Validates a proposed HVAC control action against safety bounds, PMV limits, and equipment capacity.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "cooling_setpoint": {"type": "number"},
                        "heating_setpoint": {"type": "number"},
                        "ventilation_rate": {"type": "number"},
                        "current_zone_temp": {"type": "number"},
                        "current_pmv": {"type": "number"},
                        "occupancy": {"type": "integer"}
                    },
                    "required": ["cooling_setpoint", "heating_setpoint"]
                }
            },
            {
                "name": "read_temperature",
                "description": "Reads current zone temperature and outdoor temperature from the latest simulation state.",
                "parameters": {"type": "object", "properties": {}}
            },
            {
                "name": "restart_simulation",
                "description": "Resets the simulation engine to initial state (hour 0).",
                "parameters": {"type": "object", "properties": {}}
            },
            {
                "name": "save_results",
                "description": "Saves simulation results and metrics to a CSV file.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "output_path": {"type": "string", "description": "Output CSV file path"}
                    }
                }
            }
        ]

    # --- Core Tool Implementations ---

    def parse_idf_file(self, idf_path: Optional[str] = None) -> Dict[str, Any]:
        target_path = idf_path or self.idf_path
        parser = IDFParser(target_path)
        return {
            "status": "SUCCESS",
            "building_info": parser.get_building_info(),
            "file_size_bytes": len(parser.content)
        }

    def stream_simulation_step(self, minutes_delta: float = 15.0, ai_controls: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        controls = ai_controls or self.last_ai_controls
        step_data = self.simulator.step(minutes_delta=minutes_delta, ai_controls=controls)
        return {
            "status": "SUCCESS",
            "telemetry": step_data
        }

    def apply_ecm_controls(
        self,
        cooling_setpoint: float,
        heating_setpoint: float,
        output_idf_path: str = "models/ai_optimized_building.idf",
        ventilation_rate: float = 0.6,
        economizer_active: bool = False
    ) -> Dict[str, Any]:
        # Validate safety bounds
        cool_sp = max(22.0, min(28.0, cooling_setpoint))
        heat_sp = max(18.0, min(22.0, heating_setpoint))
        
        # Deadband safety check (Cooling setpoint must be >= Heating setpoint + 1.0°C)
        if cool_sp < heat_sp + 1.0:
            cool_sp = heat_sp + 1.5

        # Save active AI controls state for continuous simulation streaming
        self.last_ai_controls = {
            "cooling_setpoint": cool_sp,
            "heating_setpoint": heat_sp,
            "ventilation_rate": ventilation_rate,
            "economizer_active": economizer_active
        }

        # Forward Injection into IDF file
        success = self.parser.inject_dynamic_setpoints(
            output_path=output_idf_path,
            heating_setpoint=heat_sp,
            cooling_setpoint=cool_sp
        )

        return {
            "status": "INJECTED" if success else "FAILED",
            "injected_controls": {
                "cooling_setpoint": cool_sp,
                "heating_setpoint": heat_sp,
                "ventilation_rate": ventilation_rate,
                "economizer_active": economizer_active,
                "output_idf": output_idf_path
            }
        }

    def extract_simulation_logs(self, err_filepath: str = "./sim_output/eplusout.err") -> Dict[str, Any]:
        log_data = IDFParser.extract_simulation_error_logs(err_filepath)
        return {
            "status": "SUCCESS",
            "log_diagnostics": log_data
        }

    def evaluate_savings_metrics(self) -> Dict[str, Any]:
        history = self.simulator.history
        if not history:
            return {"status": "NO_DATA", "metrics": {}}

        last = history[-1]
        baseline_cum_kwh = last["baseline"]["cum_kwh"]
        ai_cum_kwh = last["ai"]["cum_kwh"]

        baseline_cum_carbon = last["baseline"]["cum_carbon_kg"]
        ai_cum_carbon = last["ai"]["cum_carbon_kg"]

        kwh_savings_pct = ((baseline_cum_kwh - ai_cum_kwh) / max(0.001, baseline_cum_kwh)) * 100.0
        carbon_savings_pct = ((baseline_cum_carbon - ai_cum_carbon) / max(0.001, baseline_cum_carbon)) * 100.0

        # PMV compliance check during commercial office occupied hours (occupants > 5)
        occupied_steps = [step for step in history if step.get("occupants", 0) > 5]
        if occupied_steps:
            pmv_compliant_steps = sum(1 for step in occupied_steps if -0.5 <= step["ai"]["pmv"] <= 0.5)
            pmv_compliance_pct = (pmv_compliant_steps / len(occupied_steps)) * 100.0
        else:
            pmv_compliance_pct = 100.0

        return {
            "status": "SUCCESS",
            "metrics": {
                "total_timesteps": len(history),
                "baseline_cum_kwh": round(baseline_cum_kwh, 2),
                "ai_cum_kwh": round(ai_cum_kwh, 2),
                "kwh_saved_total": round(baseline_cum_kwh - ai_cum_kwh, 2),
                "kwh_savings_percent": round(kwh_savings_pct, 1),
                "carbon_saved_kg": round(baseline_cum_carbon - ai_cum_carbon, 2),
                "carbon_savings_percent": round(carbon_savings_pct, 1),
                "baseline_peak_kw": round(max((s["baseline"]["power_kw"] for s in history), default=0.0), 2),
                "ai_peak_kw": round(max((s["ai"]["power_kw"] for s in history), default=0.0), 2),
                "pmv_comfort_compliance_percent": round(pmv_compliance_pct, 1)
            }
        }

    # --- New Tool Implementations ---

    def read_weather(self, current_hour: float, forecast_hours: int = 4) -> Dict[str, Any]:
        """Reads weather data via the weather tool."""
        return self._get_weather_tool().execute(current_hour, forecast_hours)

    def read_power(self, include_history: bool = False) -> Dict[str, Any]:
        """Reads energy metering data via the energy tool."""
        return self._get_energy_tool().execute(include_history)

    def modify_setpoint(self, cooling_setpoint: float, heating_setpoint: float,
                        output_idf_path: str = "models/ai_optimized_building.idf") -> Dict[str, Any]:
        """Modifies IDF setpoints via the modify tool."""
        return self._get_modify_idf_tool().execute(cooling_setpoint, heating_setpoint, output_idf_path)

    def parse_logs(self, err_filepath: str = "./sim_output/eplusout.err") -> Dict[str, Any]:
        """Parses logs via the log parser tool."""
        return self._get_log_parser_tool().execute(err_filepath)

    def validate_action(self, **kwargs) -> Dict[str, Any]:
        """Validates a control action via the validation tool."""
        return self._get_validation_tool().execute(**kwargs)

    def read_temperature(self) -> Dict[str, Any]:
        """Reads current zone and outdoor temperatures from latest simulation state."""
        if not self.simulator.history:
            return {"status": "NO_DATA", "message": "No simulation data yet."}

        latest = self.simulator.history[-1]
        return {
            "status": "SUCCESS",
            "zone_temperature": latest["ai"]["temp"],
            "outdoor_temperature": latest["outdoor"]["temp"],
            "baseline_temperature": latest["baseline"]["temp"],
            "hour": latest["hour"]
        }

    def restart_simulation(self) -> Dict[str, Any]:
        """Resets the simulation to initial state."""
        self.simulator.reset()
        self.last_ai_controls = {
            "cooling_setpoint": 24.0,
            "heating_setpoint": 21.0,
            "ventilation_rate": 0.6,
            "economizer_active": False
        }
        return {"status": "RESET_SUCCESS", "message": "Simulation reset to hour 0."}

    def save_results(self, output_path: str = "energyplus/ai_results.csv") -> Dict[str, Any]:
        """Saves simulation history to CSV."""
        import csv
        import os

        history = self.simulator.history
        if not history:
            return {"status": "NO_DATA", "message": "No simulation data to save."}

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        fieldnames = [
            "minute", "hour", "outdoor_temp", "outdoor_solar", "carbon_intensity",
            "occupants", "baseline_temp", "baseline_kwh", "baseline_power_kw",
            "ai_temp", "ai_kwh", "ai_power_kw", "ai_pmv",
            "cooling_sp", "heating_sp", "kwh_saved_pct"
        ]

        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for step in history:
                writer.writerow({
                    "minute": step.get("minute"),
                    "hour": step.get("hour"),
                    "outdoor_temp": step["outdoor"]["temp"],
                    "outdoor_solar": step["outdoor"]["solar_w_m2"],
                    "carbon_intensity": step["outdoor"]["carbon_intensity_g_kwh"],
                    "occupants": step.get("occupants"),
                    "baseline_temp": step["baseline"]["temp"],
                    "baseline_kwh": step["baseline"]["cum_kwh"],
                    "baseline_power_kw": step["baseline"]["power_kw"],
                    "ai_temp": step["ai"]["temp"],
                    "ai_kwh": step["ai"]["cum_kwh"],
                    "ai_power_kw": step["ai"]["power_kw"],
                    "ai_pmv": step["ai"]["pmv"],
                    "cooling_sp": step["ai"]["cooling_sp"],
                    "heating_sp": step["ai"]["heating_sp"],
                    "kwh_saved_pct": step["savings"]["percent_kwh"]
                })

        return {
            "status": "SAVED",
            "output_path": output_path,
            "rows_written": len(history)
        }

    def execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Dispatch wrapper for MCP tool execution."""
        dispatch = {
            "parse_idf_file": self.parse_idf_file,
            "stream_simulation_step": self.stream_simulation_step,
            "apply_ecm_controls": self.apply_ecm_controls,
            "extract_simulation_logs": self.extract_simulation_logs,
            "evaluate_savings_metrics": self.evaluate_savings_metrics,
            "read_weather": self.read_weather,
            "read_power": self.read_power,
            "modify_setpoint": self.modify_setpoint,
            "parse_logs": self.parse_logs,
            "validate_action": self.validate_action,
            "read_temperature": self.read_temperature,
            "restart_simulation": self.restart_simulation,
            "save_results": self.save_results,
        }

        handler = dispatch.get(tool_name)
        if handler:
            return handler(**arguments) if arguments else handler()
        return {"status": "ERROR", "message": f"Unknown tool: {tool_name}"}
