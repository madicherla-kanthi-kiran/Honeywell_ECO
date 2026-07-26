"""
EnergyPlus API Interface Layer.
Provides a unified interface to the EnergyPlus simulation engine,
bridging native PyEnergyPlus Runtime API and physics emulator modes.
"""

import os
from typing import Dict, Any, Optional
from src.engine.energyplus_wrapper import EnergyPlusWrapper
from src.engine.physics_simulator import BuildingPhysicsEngine


class EnergyPlusAPI:
    """
    High-level EnergyPlus API bridge.
    Wraps both native EnergyPlus binary execution and the physics-based
    emulator behind a single interface.
    """

    def __init__(self, idf_path: str = "models/baseline_building.idf",
                 mode: str = "physics", output_dir: str = "energyplus/output"):
        self.idf_path = idf_path
        self.mode = mode
        self.output_dir = output_dir
        self.wrapper = EnergyPlusWrapper(idf_path, output_dir)
        self.engine = self.wrapper.physics_engine

    def initialize(self) -> Dict[str, Any]:
        """Initializes the simulation engine and returns system info."""
        self.engine.reset()
        return {
            "status": "INITIALIZED",
            "mode": self.mode,
            "idf_path": self.idf_path,
            "ep_binary": self.wrapper.ep_executable or "Not detected (using physics emulator)",
            "zone_area_m2": self.engine.zone_area,
            "zone_volume_m3": self.engine.zone_volume,
            "timestep_minutes": 15
        }

    def step(self, minutes_delta: float = 15.0,
             ai_controls: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Advances the simulation by one timestep and returns telemetry."""
        return self.engine.step(minutes_delta=minutes_delta, ai_controls=ai_controls)

    def run_full(self, duration_hours: float = 24.0,
                 ai_controls: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Runs a complete simulation for the specified duration."""
        return self.wrapper.run_simulation(duration_hours, ai_controls)

    def reset(self):
        """Resets the simulation to initial state."""
        self.engine.reset()

    def get_history(self):
        """Returns accumulated simulation history."""
        return self.engine.history

    @property
    def current_timestep(self) -> int:
        """Returns current simulation minute."""
        return self.engine.current_time_step
