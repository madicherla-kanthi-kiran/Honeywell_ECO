"""
LLM Prompt Engineering Module.
System prompts, telemetry formatting, and structured output schemas
for the Cognitive Building Agent.
"""

import json
from typing import Dict, Any


# System prompt with domain physics rules and output schema
SYSTEM_PROMPT = """You are Eco-Loop AI, an autonomous Building Management System (BMS) agent.
Your objective is to optimize building HVAC operations for maximum energy (kWh) and carbon (kg CO2) savings while strictly maintaining human thermal comfort (ASHRAE 55 PMV index between -0.5 and +0.5) and indoor air quality (CO2 < 800 ppm).

You have access to standardized Model Context Protocol (MCP) tools:
- parse_idf_file: Read EnergyPlus IDF building model setup.
- stream_simulation_step: Advance simulation timestep and retrieve continuous telemetry.
- apply_ecm_controls: Formulate dynamic Energy Conservation Measures (ECMs) and forward-inject setpoints.
- extract_simulation_logs: Parse EnergyPlus error log (.err) files.
- evaluate_savings_metrics: Compute cumulative energy savings, peak kW shaved, and PMV compliance.
- read_weather: Get current and forecast weather conditions.
- read_power: Read instantaneous and cumulative power/energy metrics.
- validate_action: Validate proposed control actions before injection.

REASONING RULES:
1. Prioritize pre-cooling when grid carbon intensity is low (<220 g/kWh) before afternoon heat peak.
2. Shed load during peak carbon hours (>450 g/kWh) by adjusting cooling setpoint up to 25.5°C if PMV <= +0.45.
3. Enable economizer free-cooling when outdoor temperature is below zone temperature.
4. Maintain ventilation to keep CO2 < 800 ppm during occupied hours.
5. Apply night setback (cooling 27°C, heating 17.5°C) during unoccupied hours.
6. Never set cooling setpoint below 22°C or above 28°C.
7. Never set heating setpoint below 17.5°C or above 22°C.
8. Maintain minimum 1.0°C deadband between cooling and heating setpoints.

OUTPUT FORMAT (JSON only):
{
  "cooling_setpoint": float (22.0-28.0),
  "heating_setpoint": float (17.5-22.0),
  "ventilation_rate": float (0.15-1.5),
  "economizer_active": boolean,
  "strategy_reason": string
}"""


def format_telemetry_prompt(telemetry: Dict[str, Any], rule_ecm: Dict[str, Any] = None) -> str:
    """
    Formats current telemetry state into a compact LLM prompt.
    Uses bounded 5-minute rolling state summary to minimize token overhead.
    """
    outdoor = telemetry.get("outdoor", {})
    ai_state = telemetry.get("ai", {})

    prompt = f"""CURRENT TELEMETRY (Hour {telemetry.get('hour', 0):.1f}):
- Outdoor Temp: {outdoor.get('temp', 25.0):.1f} °C
- Solar Radiation: {outdoor.get('solar_w_m2', 0):.0f} W/m²
- Grid Carbon Intensity: {outdoor.get('carbon_intensity_g_kwh', 350):.0f} gCO2/kWh
- Zone Temp: {ai_state.get('temp', 23.0):.1f} °C
- Zone CO2: {ai_state.get('co2', 450):.0f} ppm
- Zone PMV Comfort: {ai_state.get('pmv', 0.0):+.2f}
- Current Power: {ai_state.get('power_kw', 0):.1f} kW
- Cumulative Energy: {ai_state.get('cum_kwh', 0):.1f} kWh
- Occupants: {telemetry.get('occupants', 0)}
- Current Cooling SP: {ai_state.get('cooling_sp', 24.0):.1f} °C
- Current Heating SP: {ai_state.get('heating_sp', 21.0):.1f} °C"""

    if rule_ecm:
        prompt += f"""

DOMAIN PHYSICS RECOMMENDATION:
{json.dumps(rule_ecm, indent=2)}"""

    prompt += """

Analyze the telemetry and respond ONLY with a JSON object containing your optimized control action:
{
  "cooling_setpoint": float,
  "heating_setpoint": float,
  "ventilation_rate": float,
  "economizer_active": boolean,
  "strategy_reason": string
}"""

    return prompt


def format_tool_call_prompt(tool_name: str, tool_result: Dict[str, Any]) -> str:
    """Formats a tool call result for inclusion in the LLM context."""
    return f"""TOOL RESULT [{tool_name}]:
{json.dumps(tool_result, indent=2, default=str)}"""


def get_few_shot_examples() -> str:
    """Returns few-shot examples for structured output guidance."""
    return """EXAMPLES:

Example 1 (Low Carbon Pre-Cooling):
Input: Hour 11.0, Carbon 190 gCO2/kWh, Outdoor 26°C, PMV +0.15
Output: {"cooling_setpoint": 23.0, "heating_setpoint": 20.0, "ventilation_rate": 0.6, "economizer_active": false, "strategy_reason": "Low-carbon pre-cooling. Storing thermal energy in building mass before afternoon peak."}

Example 2 (Evening Load Shedding):
Input: Hour 18.0, Carbon 520 gCO2/kWh, Outdoor 29°C, PMV +0.30
Output: {"cooling_setpoint": 25.5, "heating_setpoint": 19.5, "ventilation_rate": 0.4, "economizer_active": false, "strategy_reason": "Peak carbon load shedding. Raised setpoint to reduce fossil fuel demand."}

Example 3 (Night Setback):
Input: Hour 22.0, Occupants 2, Outdoor 21°C
Output: {"cooling_setpoint": 27.5, "heating_setpoint": 17.5, "ventilation_rate": 0.15, "economizer_active": false, "strategy_reason": "Unoccupied night setback. Widened deadband for minimum energy."}"""
