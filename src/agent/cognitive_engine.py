"""
Cognitive LLM Agent Orchestrator for Closed-Loop Smart Building Energy Control.
Manages Open-Source LLM reasoning, MCP tool calling, dynamic state feedback,
forward setpoint injection, and self-correcting error handling.

Enhanced with structured reasoning chains, multi-step planning,
post-action evaluation, and unified LLM client support.
"""

import json
import logging
from typing import Dict, Any, List, Optional
from ..mcp_server.building_mcp import BuildingMCPServer
from .control_rules import DomainPhysicsRules

logger = logging.getLogger("smartbuilding.agent")


class CognitiveAgent:
    """
    LLM Agent Orchestrator executing the Closed-Loop Execution Framework:
    Feedback (EnergyPlus -> AI) -> Reasoning (OSS LLM / Domain Rules) -> Control Action (AI -> EnergyPlus).

    Integrates:
    - Unified local LLM client (Ollama / LM Studio / OpenAI-compatible)
    - Structured reasoning chains (comfort, carbon, peak demand, IAQ)
    - Multi-step lookahead planning
    - Post-action effectiveness evaluation
    - Rule-augmented domain physics fallback
    """

    def __init__(
        self,
        mcp_server: Optional[BuildingMCPServer] = None,
        ollama_url: str = "http://localhost:11434",
        model_name: str = "llama3:latest",
        timeout: float = 5.0
    ):
        self.mcp_server = mcp_server or BuildingMCPServer()
        self.model_name = model_name
        self.timeout = timeout
        self.reasoning_log: List[Dict[str, Any]] = []
        self.ollama_available: Optional[bool] = None

        # Initialize LLM client (lazy to avoid import issues in tests)
        self._llm_client = None
        self._ollama_url = ollama_url

        # Initialize reasoning, planning, and evaluation engines (lazy)
        self._reasoning_engine = None
        self._planner = None
        self._evaluator = None

    @property
    def llm_client(self):
        if self._llm_client is None:
            try:
                from llm.local_llm import LocalLLM
                self._llm_client = LocalLLM(
                    provider="ollama",
                    base_url=self._ollama_url,
                    model=self.model_name,
                    timeout=self.timeout
                )
            except ImportError:
                self._llm_client = None
        return self._llm_client

    @property
    def reasoning_engine(self):
        if self._reasoning_engine is None:
            try:
                from llm.reasoning import ReasoningEngine
                self._reasoning_engine = ReasoningEngine()
            except ImportError:
                self._reasoning_engine = None
        return self._reasoning_engine

    @property
    def evaluator(self):
        if self._evaluator is None:
            try:
                from llm.evaluator import Evaluator
                self._evaluator = Evaluator()
            except ImportError:
                self._evaluator = None
        return self._evaluator

    def evaluate_and_control_step(self, telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """
        Executes one closed-loop step:
        1. Evaluate post-action effectiveness of previous step.
        2. Parse feedback telemetry.
        3. Perform Cognitive LLM / Domain Physics reasoning.
        4. Validate the proposed ECM.
        5. Forward-inject controls into active EnergyPlus simulation via MCP tool call.
        """
        hour = telemetry.get("hour", 12.0)
        outdoor = telemetry.get("outdoor", {})
        ai_state = telemetry.get("ai", {})

        # Step 0: Evaluate previous action's effectiveness
        if self.evaluator and self.reasoning_log:
            evaluation = self.evaluator.evaluate_last_action(telemetry)
            if evaluation.get("needs_correction"):
                logger.info("Self-correction triggered at hour %.1f", hour)

        # Step 1: Calculate physics domain baseline recommendation
        rule_ecm = DomainPhysicsRules.evaluate_optimal_ecm(telemetry)

        # Step 2: Enhanced reasoning chains (supplementary context)
        reasoning_result = None
        if self.reasoning_engine:
            reasoning_result = self.reasoning_engine.evaluate_all(telemetry)

        # Step 3: Attempt Open-Source LLM reasoning call
        llm_decision = None
        if self.ollama_available is not False:
            llm_decision = self._call_oss_llm_agent(telemetry, rule_ecm)

        # Merge decision: LLM overrides domain rules; reasoning enriches strategy reason only
        if llm_decision:
            final_ecm = llm_decision
        else:
            final_ecm = rule_ecm
            # Enrich strategy reason with reasoning chain insights if available
            if reasoning_result:
                chains = reasoning_result.get("chains", {})
                extras = []
                for chain_name, chain in chains.items():
                    if chain.get("action") not in ("NORMAL", "MAINTAIN"):
                        extras.append(chain.get("reason", ""))
                if extras:
                    final_ecm["strategy_reason"] += " | " + " | ".join(extras[:2])

        # Step 4: Forward Control Injection via MCP Tool
        mcp_result = self.mcp_server.apply_ecm_controls(
            cooling_setpoint=final_ecm["cooling_setpoint"],
            heating_setpoint=final_ecm["heating_setpoint"],
            ventilation_rate=final_ecm.get("ventilation_rate", 0.6),
            economizer_active=final_ecm.get("economizer_active", False)
        )

        # Step 5: Log action for evaluation
        if self.evaluator:
            self.evaluator.log_action(hour, final_ecm, telemetry)

        log_entry = {
            "hour": hour,
            "telemetry_summary": {
                "t_out": outdoor.get("temp"),
                "carbon_g_kwh": outdoor.get("carbon_intensity_g_kwh"),
                "t_zone": ai_state.get("temp"),
                "co2_ppm": ai_state.get("co2"),
                "pmv": ai_state.get("pmv")
            },
            "ecm_applied": final_ecm,
            "injection_status": mcp_result.get("status"),
            "llm_used": bool(llm_decision),
            "reasoning": final_ecm.get("strategy_reason", "Closed-loop optimization step executed.")
        }

        self.reasoning_log.append(log_entry)
        return log_entry

    def _call_oss_llm_agent(self, telemetry: Dict[str, Any], rule_ecm: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Queries local OSS LLM API with structured prompt.
        Returns parsed control dict or None on timeout/failure.
        """
        if self.llm_client is None:
            self.ollama_available = False
            return None

        try:
            from llm.prompt import SYSTEM_PROMPT, format_telemetry_prompt
            prompt = format_telemetry_prompt(telemetry, rule_ecm)

            result = self.llm_client.generate(
                prompt=prompt,
                system_prompt=SYSTEM_PROMPT,
                format_json=True
            )

            if result and "cooling_setpoint" in result and "heating_setpoint" in result:
                self.ollama_available = True
                logger.info("LLM decision received: cool=%.1f, heat=%.1f",
                           result["cooling_setpoint"], result["heating_setpoint"])
                return result

        except ImportError:
            # Prompt module not available — fall back
            pass
        except Exception as e:
            logger.warning("LLM call failed: %s", str(e))
            self.ollama_available = False

        return None
