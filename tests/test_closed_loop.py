"""
End-to-end closed-loop simulation integration tests.
"""

import pytest
from src.mcp_server.building_mcp import BuildingMCPServer
from src.agent.cognitive_engine import CognitiveAgent

def test_closed_loop_full_day_execution():
    mcp_server = BuildingMCPServer(idf_path="models/baseline_building.idf")
    agent = CognitiveAgent(mcp_server=mcp_server)

    # Execute 96 timesteps (24 hours)
    for _ in range(96):
        sim_data = mcp_server.stream_simulation_step(minutes_delta=15.0)
        telemetry = sim_data["telemetry"]
        control_log = agent.evaluate_and_control_step(telemetry)

        assert control_log["injection_status"] == "INJECTED"

    # Evaluate quantitative savings
    savings = mcp_server.evaluate_savings_metrics()["metrics"]

    assert savings["total_timesteps"] == 96
    assert savings["kwh_savings_percent"] > 10.0  # Must show >10% savings
    assert savings["pmv_comfort_compliance_percent"] >= 80.0  # Must maintain thermal comfort
