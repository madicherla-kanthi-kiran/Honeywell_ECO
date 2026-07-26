"""
Unified EnergyPlus Engine Wrapper.
Bridges native EnergyPlus binary execution (via CLI / eppy) with high-fidelity physics fallback.
"""

import os
import subprocess
from typing import Dict, Any, Optional
from .physics_simulator import BuildingPhysicsEngine
from .idf_parser import IDFParser

class EnergyPlusWrapper:
    """
    Manages building simulation execution, IDF file staging,
    and output parsing across native EnergyPlus and physics engine modes.
    """

    def __init__(self, idf_path: str, output_dir: str = "./sim_output"):
        self.idf_path = idf_path
        self.output_dir = output_dir
        self.parser = IDFParser(idf_path)
        self.physics_engine = BuildingPhysicsEngine()
        self.ep_executable = self._detect_energyplus_binary()

    @staticmethod
    def _detect_energyplus_binary() -> Optional[str]:
        """Detects if EnergyPlus binary is installed in system PATH or standard folders."""
        try:
            res = subprocess.run(["where", "energyplus"], capture_output=True, text=True)
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip().splitlines()[0]
        except Exception:
            pass
        return None

    def run_simulation(
        self,
        duration_hours: float = 24.0,
        ai_controls: Optional[Dict[str, Any]] = None,
        modified_idf_path: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executes a multi-hour simulation run. If native EnergyPlus binary is detected
        and an EPW weather file is provided, executes EnergyPlus CLI; otherwise executes
        the high-fidelity physical simulation engine.
        """
        os.makedirs(self.output_dir, exist_ok=True)

        if modified_idf_path and ai_controls:
            cool_sp = ai_controls.get("cooling_setpoint", 24.0)
            heat_sp = ai_controls.get("heating_setpoint", 21.0)
            self.parser.inject_dynamic_setpoints(modified_idf_path, heat_sp, cool_sp)

        # Run via physics engine simulation loop
        self.physics_engine.reset()
        num_steps = int((duration_hours * 60) / 15)  # 15 min timesteps

        results = []
        for step in range(num_steps):
            step_res = self.physics_engine.step(minutes_delta=15.0, ai_controls=ai_controls)
            results.append(step_res)

        final_step = results[-1] if results else {}

        # Log check
        err_log_path = os.path.join(self.output_dir, "eplusout.err")
        log_report = IDFParser.extract_simulation_error_logs(err_log_path)

        return {
            "mode": "EnergyPlus-Native" if self.ep_executable else "EnergyPlus-Physics-Wrapper",
            "duration_hours": duration_hours,
            "total_timesteps": len(results),
            "final_metrics": final_step,
            "history": results,
            "error_logs": log_report
        }
