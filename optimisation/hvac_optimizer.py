"""
Multi-Objective HVAC Optimizer.
Balances energy consumption, thermal comfort (PMV), carbon emissions,
and electricity cost to determine optimal setpoints.
"""

from typing import Dict, Any, Optional, Tuple
from src.engine.physics_simulator import BuildingPhysicsEngine


class HVACOptimizer:
    """
    Multi-objective optimizer for HVAC control setpoints.
    Evaluates candidate setpoint combinations against energy, comfort,
    carbon, and cost objectives to find the Pareto-optimal action.
    """

    # Objective weights (sum to 1.0)
    DEFAULT_WEIGHTS = {
        "energy": 0.30,
        "comfort": 0.30,
        "carbon": 0.25,
        "cost": 0.15
    }

    # Candidate setpoint search space
    COOLING_CANDIDATES = [23.0, 23.5, 24.0, 24.5, 25.0, 25.5, 26.0, 26.5, 27.0]
    HEATING_CANDIDATES = [17.5, 18.0, 18.5, 19.0, 19.5, 20.0, 20.5, 21.0]
    VENT_CANDIDATES = [0.3, 0.5, 0.6, 0.8, 1.0, 1.2]

    def __init__(self, weights: Optional[Dict[str, float]] = None):
        self.weights = weights or self.DEFAULT_WEIGHTS

    def optimize(self, telemetry: Dict[str, Any],
                 electricity_price: float = 0.12,
                 carbon_intensity: float = 350.0) -> Dict[str, Any]:
        """
        Evaluates candidate setpoint combinations and returns the optimal action.

        Args:
            telemetry: Current simulation state.
            electricity_price: Current electricity rate ($/kWh).
            carbon_intensity: Current grid carbon intensity (gCO2/kWh).

        Returns:
            Dict with optimal setpoints and objective scores.
        """
        outdoor = telemetry.get("outdoor", {})
        ai_state = telemetry.get("ai", {})
        occupants = telemetry.get("occupants", 0)
        hour = telemetry.get("hour", 12.0)
        t_zone = ai_state.get("temp", 23.0)
        t_out = outdoor.get("temp", 25.0)
        co2_ppm = ai_state.get("co2", 450.0)

        best_score = -float("inf")
        best_action = None

        # Unoccupied hours: skip optimization, use night setback
        if occupants <= 2 and (hour >= 20.0 or hour < 6.0):
            return {
                "cooling_setpoint": 27.5,
                "heating_setpoint": 17.5,
                "ventilation_rate": 0.15,
                "economizer_active": False,
                "strategy_reason": "Night setback — unoccupied hours.",
                "optimization_score": 1.0
            }

        for cool_sp in self.COOLING_CANDIDATES:
            for heat_sp in self.HEATING_CANDIDATES:
                # Skip invalid combinations (deadband)
                if cool_sp < heat_sp + 1.0:
                    continue

                for vent_rate in self.VENT_CANDIDATES:
                    # Evaluate economizer feasibility
                    economizer = t_out < t_zone and t_zone > cool_sp - 0.5

                    score = self._evaluate_candidate(
                        cool_sp, heat_sp, vent_rate, economizer,
                        t_zone, t_out, co2_ppm, occupants,
                        electricity_price, carbon_intensity
                    )

                    if score > best_score:
                        best_score = score
                        best_action = {
                            "cooling_setpoint": cool_sp,
                            "heating_setpoint": heat_sp,
                            "ventilation_rate": vent_rate,
                            "economizer_active": economizer
                        }

        if best_action:
            best_action["optimization_score"] = round(best_score, 4)
            best_action["strategy_reason"] = self._generate_reason(
                best_action, t_out, carbon_intensity, electricity_price, co2_ppm
            )

        return best_action or {
            "cooling_setpoint": 24.0,
            "heating_setpoint": 21.0,
            "ventilation_rate": 0.6,
            "economizer_active": False,
            "strategy_reason": "Default fallback setpoints.",
            "optimization_score": 0.0
        }

    def _evaluate_candidate(
        self, cool_sp: float, heat_sp: float, vent_rate: float, economizer: bool,
        t_zone: float, t_out: float, co2_ppm: float, occupants: int,
        electricity_price: float, carbon_intensity: float
    ) -> float:
        """Scores a candidate setpoint combination across all objectives."""

        # 1. Energy score: Higher cooling SP = less cooling energy needed
        energy_score = (cool_sp - 22.0) / 6.0  # Normalized 0-1

        # 2. Comfort score: PMV closest to 0
        estimated_temp = min(cool_sp, max(heat_sp, t_zone))
        pmv = BuildingPhysicsEngine.calculate_pmv(estimated_temp, 50.0)
        comfort_score = max(0.0, 1.0 - abs(pmv) / 0.5)  # 1.0 at PMV=0, 0.0 at |PMV|=0.5

        # Penalize hard violations
        if abs(pmv) > 0.5:
            comfort_score = -1.0

        # CO2 penalty
        if co2_ppm > 800 and vent_rate < 0.6:
            comfort_score -= 0.5

        # 3. Carbon score: Prefer higher SP when carbon is high
        if carbon_intensity > 450:
            carbon_score = (cool_sp - 22.0) / 6.0  # Reward high SP
        elif carbon_intensity < 220:
            carbon_score = (26.0 - cool_sp) / 4.0  # Reward low SP (pre-cool)
        else:
            carbon_score = 0.5

        # Economizer bonus
        if economizer:
            carbon_score += 0.2

        # 4. Cost score: Avoid high power during peak prices
        if electricity_price > 0.18:
            cost_score = (cool_sp - 22.0) / 6.0  # Shed load
        else:
            cost_score = 0.5

        # Weighted combination
        total = (
            self.weights["energy"] * energy_score +
            self.weights["comfort"] * comfort_score +
            self.weights["carbon"] * carbon_score +
            self.weights["cost"] * cost_score
        )

        return total

    @staticmethod
    def _generate_reason(action: Dict[str, Any], t_out: float,
                         carbon_intensity: float, price: float, co2: float) -> str:
        """Generates a human-readable strategy explanation."""
        reasons = []

        if action.get("economizer_active"):
            reasons.append("Economizer free-cooling active")

        if carbon_intensity < 220:
            reasons.append("Low-carbon pre-cooling")
        elif carbon_intensity > 450:
            reasons.append("High-carbon load shedding")

        if price > 0.18:
            reasons.append("Peak pricing — demand reduction")

        if co2 > 800:
            reasons.append("IAQ ventilation boost")

        cool_sp = action.get("cooling_setpoint", 24.0)
        if cool_sp >= 26.0:
            reasons.append(f"Wide deadband ({cool_sp}°C) for energy savings")
        elif cool_sp <= 23.5:
            reasons.append(f"Aggressive cooling ({cool_sp}°C) for thermal mass storage")

        return " | ".join(reasons) if reasons else "Balanced multi-objective optimization"
