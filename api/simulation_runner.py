"""
Simulation Runner Module.
High-level entry point for running simulations in various modes:
CLI demo, full batch, single-step, or API-driven.
"""

import logging
from typing import Dict, Any, Optional
from api.runtime_controller import RuntimeController
from src.mcp_server.building_mcp import BuildingMCPServer
from src.agent.cognitive_engine import CognitiveAgent
from database.history import SimulationDB

logger = logging.getLogger("smartbuilding.runner")


class SimulationRunner:
    """
    High-level simulation runner providing different execution modes
    for the SmartBuildingAI platform.
    """

    def __init__(self, idf_path: str = "models/baseline_building.idf",
                 db_path: str = "database/smartbuilding.db"):
        self.idf_path = idf_path
        self.db = SimulationDB(db_path)
        self.mcp_server = BuildingMCPServer(idf_path=idf_path)
        self.agent = CognitiveAgent(mcp_server=self.mcp_server)
        self.controller = RuntimeController(
            mcp_server=self.mcp_server,
            agent=self.agent,
            db=self.db
        )

    def run_24h_demo(self) -> Dict[str, Any]:
        """Runs a full 24-hour autonomous closed-loop simulation."""
        logger.info("Starting 24-hour demo simulation")
        return self.controller.run_full_day()

    def run_single_step(self) -> Dict[str, Any]:
        """Executes a single 15-minute timestep."""
        return self.controller.execute_step()

    def reset(self):
        """Resets all simulation state."""
        self.mcp_server.simulator.reset()
        self.agent.reasoning_log = []
        self.controller.step_count = 0
        self.controller.history = []

    def get_savings(self) -> Dict[str, Any]:
        """Returns current cumulative savings metrics."""
        return self.mcp_server.evaluate_savings_metrics()

    def get_building_info(self) -> Dict[str, Any]:
        """Returns parsed building model information."""
        return self.mcp_server.parse_idf_file()

    def export(self, path: str = "energyplus/ai_results.csv"):
        """Exports results to CSV."""
        self.controller.export_results(path)
