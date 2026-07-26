"""
Runtime Controller Module.
Orchestrates the closed-loop simulation pipeline: sensor collection,
AI reasoning, validation, actuation, and database persistence.
"""

import logging
from typing import Dict, Any, Optional, List
from api.sensor_reader import SensorDataCollector
from api.actuator import HVACActuator
from database.history import SimulationDB

logger = logging.getLogger("smartbuilding.runtime")


class RuntimeController:
    """
    Central controller orchestrating the closed-loop feedback pipeline:
    EnergyPlus → Sensor Collector → Database → MCP → LLM → Validation → Actuator → EnergyPlus
    """

    def __init__(self, mcp_server=None, agent=None, db: Optional[SimulationDB] = None):
        self.mcp_server = mcp_server
        self.agent = agent
        self.db = db or SimulationDB()
        self.sensor_collector = SensorDataCollector(self.db)
        self.actuator = HVACActuator(mcp_server)
        self.current_run_id: Optional[str] = None
        self.step_count = 0
        self.history: List[Dict[str, Any]] = []

    def start_run(self, duration_hours: float = 24.0, idf_path: str = "") -> str:
        """Initializes a new simulation run and returns the run_id."""
        self.current_run_id = self.db.create_run(
            duration_hours=duration_hours,
            idf_path=idf_path
        )
        self.step_count = 0
        self.history = []
        self.sensor_collector.reset()

        if self.mcp_server:
            self.mcp_server.simulator.reset()
        if self.agent:
            self.agent.reasoning_log = []

        logger.info("Simulation run started: %s", self.current_run_id)
        return self.current_run_id

    def execute_step(self) -> Dict[str, Any]:
        """
        Executes one complete closed-loop iteration:
        1. Read sensor data from simulation
        2. Feed to LLM agent for reasoning
        3. Validate the proposed control action
        4. Apply via actuator
        5. Log everything to database
        """
        if not self.current_run_id:
            self.start_run()

        self.step_count += 1

        # Step 1: Read sensors (advance simulation)
        sim_data = self.mcp_server.stream_simulation_step(minutes_delta=15.0)
        telemetry = sim_data["telemetry"]

        # Step 2: Collect and normalize sensor data
        sensor_snapshot = self.sensor_collector.collect_step(self.current_run_id, telemetry)

        # Step 3: LLM agent reasoning
        control_log = self.agent.evaluate_and_control_step(telemetry)

        # Step 4: Log control action to database
        self.db.log_control_action(self.current_run_id, self.step_count, control_log)

        # Step 5: Build step result
        step_result = {
            "step": self.step_count,
            "run_id": self.current_run_id,
            "telemetry": telemetry,
            "sensor_snapshot": sensor_snapshot,
            "control_log": control_log
        }
        self.history.append(step_result)

        logger.info(
            "Step %d | Hour %.1f | AI Temp: %.1f°C | PMV: %+.2f | Power: %.1f kW | Strategy: %s",
            self.step_count, telemetry.get("hour", 0),
            telemetry.get("ai", {}).get("temp", 0),
            telemetry.get("ai", {}).get("pmv", 0),
            telemetry.get("ai", {}).get("power_kw", 0),
            control_log.get("reasoning", "")[:60]
        )

        return step_result

    def run_full_day(self) -> Dict[str, Any]:
        """Executes a complete 24-hour closed-loop simulation (96 steps)."""
        run_id = self.start_run(duration_hours=24.0)

        for _ in range(96):
            self.execute_step()

        # Mark run as complete
        self.db.complete_run(run_id, self.step_count)

        # Compute final savings
        savings = self.mcp_server.evaluate_savings_metrics().get("metrics", {})

        logger.info(
            "Run %s completed. Energy saved: %.1f%%, Carbon reduced: %.1f%%",
            run_id,
            savings.get("kwh_savings_percent", 0),
            savings.get("carbon_savings_percent", 0)
        )

        return {
            "run_id": run_id,
            "total_steps": self.step_count,
            "summary_savings": savings,
            "history": self.history,
            "agent_logs": self.agent.reasoning_log if self.agent else []
        }

    def export_results(self, output_path: str = "energyplus/ai_results.csv"):
        """Exports the current run's data to CSV."""
        if self.current_run_id:
            self.db.export_csv(self.current_run_id, output_path)
            logger.info("Results exported to %s", output_path)
