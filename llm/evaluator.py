"""
Post-Action Evaluator Module.
Evaluates whether the last ECM action achieved its intended goal
and provides self-correction feedback.
"""

from typing import Dict, Any, List, Optional


class Evaluator:
    """
    Post-action evaluator for closed-loop self-correction.
    Compares expected outcomes against actual telemetry to assess
    ECM effectiveness and trigger corrective adjustments.
    """

    def __init__(self):
        self.action_history: List[Dict[str, Any]] = []
        self.evaluation_history: List[Dict[str, Any]] = []

    def log_action(self, hour: float, ecm: Dict[str, Any], telemetry: Dict[str, Any]):
        """Logs an action with its pre-action telemetry context."""
        self.action_history.append({
            "hour": hour,
            "ecm": ecm,
            "pre_telemetry": {
                "temp": telemetry.get("ai", {}).get("temp"),
                "pmv": telemetry.get("ai", {}).get("pmv"),
                "co2": telemetry.get("ai", {}).get("co2"),
                "power_kw": telemetry.get("ai", {}).get("power_kw")
            }
        })

    def evaluate_last_action(self, current_telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """
        Evaluates the effectiveness of the most recent control action
        by comparing pre-action and post-action telemetry.
        """
        if not self.action_history:
            return {"status": "NO_HISTORY", "effectiveness": "N/A"}

        last_action = self.action_history[-1]
        pre = last_action["pre_telemetry"]
        ecm = last_action["ecm"]
        ai = current_telemetry.get("ai", {})

        post = {
            "temp": ai.get("temp"),
            "pmv": ai.get("pmv"),
            "co2": ai.get("co2"),
            "power_kw": ai.get("power_kw")
        }

        # Evaluate comfort effectiveness
        pre_pmv = pre.get("pmv", 0) or 0
        post_pmv = post.get("pmv", 0) or 0
        pmv_improved = abs(post_pmv) < abs(pre_pmv)
        pmv_compliant = abs(post_pmv) <= 0.5

        # Evaluate energy effectiveness
        pre_power = pre.get("power_kw", 0) or 0
        post_power = post.get("power_kw", 0) or 0
        power_reduced = post_power < pre_power

        # Evaluate IAQ
        pre_co2 = pre.get("co2", 450) or 450
        post_co2 = post.get("co2", 450) or 450
        co2_improved = post_co2 < pre_co2 or post_co2 < 800

        # Overall effectiveness score
        score = 0
        max_score = 3
        if pmv_compliant:
            score += 1
        if power_reduced:
            score += 1
        if co2_improved:
            score += 1

        effectiveness = score / max_score

        # Determine if correction needed
        corrections_needed = []
        if not pmv_compliant:
            if post_pmv > 0.5:
                corrections_needed.append("Lower cooling setpoint (PMV too high)")
            elif post_pmv < -0.5:
                corrections_needed.append("Raise heating setpoint (PMV too low)")

        if post_co2 > 800:
            corrections_needed.append("Increase ventilation rate (CO2 too high)")

        evaluation = {
            "status": "EVALUATED",
            "hour": last_action["hour"],
            "ecm_applied": ecm,
            "changes": {
                "temp": {"before": pre.get("temp"), "after": post.get("temp")},
                "pmv": {"before": pre_pmv, "after": post_pmv, "improved": pmv_improved},
                "power_kw": {"before": pre_power, "after": post_power, "reduced": power_reduced},
                "co2": {"before": pre_co2, "after": post_co2, "improved": co2_improved}
            },
            "effectiveness_score": round(effectiveness, 2),
            "pmv_compliant": pmv_compliant,
            "needs_correction": len(corrections_needed) > 0,
            "corrections": corrections_needed
        }

        self.evaluation_history.append(evaluation)
        return evaluation

    def get_correction_ecm(self, evaluation: Dict[str, Any],
                           current_ecm: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        If the last action needs correction, returns an adjusted ECM.
        Returns None if no correction needed.
        """
        if not evaluation.get("needs_correction"):
            return None

        corrected = dict(current_ecm)
        corrections = evaluation.get("corrections", [])

        for correction in corrections:
            if "cooling setpoint" in correction.lower():
                corrected["cooling_setpoint"] = max(22.0, corrected.get("cooling_setpoint", 24.0) - 0.5)
            elif "heating setpoint" in correction.lower():
                corrected["heating_setpoint"] = min(22.0, corrected.get("heating_setpoint", 21.0) + 0.5)
            elif "ventilation" in correction.lower():
                corrected["ventilation_rate"] = min(1.5, corrected.get("ventilation_rate", 0.6) + 0.3)

        corrected["strategy_reason"] = (
            f"Self-correction applied: {'; '.join(corrections)}. "
            f"Previous effectiveness: {evaluation['effectiveness_score']:.0%}"
        )

        return corrected

    def get_performance_summary(self) -> Dict[str, Any]:
        """Returns a summary of evaluation performance across all actions."""
        if not self.evaluation_history:
            return {"status": "NO_DATA"}

        scores = [e["effectiveness_score"] for e in self.evaluation_history]
        corrections = sum(1 for e in self.evaluation_history if e.get("needs_correction"))

        return {
            "total_evaluations": len(self.evaluation_history),
            "avg_effectiveness": round(sum(scores) / len(scores), 2),
            "corrections_applied": corrections,
            "correction_rate": round(corrections / len(self.evaluation_history), 2),
            "min_effectiveness": round(min(scores), 2),
            "max_effectiveness": round(max(scores), 2)
        }
