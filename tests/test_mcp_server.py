"""
Unit tests for BuildingMCPServer module.
"""

import pytest
from src.mcp_server.building_mcp import BuildingMCPServer

def test_mcp_tool_definitions():
    server = BuildingMCPServer()
    tools = server.get_tool_definitions()
    tool_names = [t["name"] for t in tools]

    assert "parse_idf_file" in tool_names
    assert "stream_simulation_step" in tool_names
    assert "apply_ecm_controls" in tool_names
    assert "extract_simulation_logs" in tool_names
    assert "evaluate_savings_metrics" in tool_names

def test_mcp_tool_execution():
    server = BuildingMCPServer()
    
    # 1. Test parse_idf_file
    res_parse = server.execute_tool("parse_idf_file", {"idf_path": "models/baseline_building.idf"})
    assert res_parse["status"] == "SUCCESS"

    # 2. Test stream_simulation_step
    res_stream = server.execute_tool("stream_simulation_step", {"minutes_delta": 15.0})
    assert res_stream["status"] == "SUCCESS"
    assert "telemetry" in res_stream

    # 3. Test apply_ecm_controls
    res_ecm = server.execute_tool("apply_ecm_controls", {
        "cooling_setpoint": 25.0,
        "heating_setpoint": 20.0,
        "output_idf_path": "models/ai_optimized_building.idf"
    })
    assert res_ecm["status"] == "INJECTED"
