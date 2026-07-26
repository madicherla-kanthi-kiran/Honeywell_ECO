"""
Baseline vs AI Comparison Module.
Formats and structures comparison data for the dashboard.
"""

from typing import Dict, Any, List


class ComparisonFormatter:
    """Formats baseline vs AI comparison data for dashboard display."""

    @staticmethod
    def format_savings_summary(savings: Dict[str, Any]) -> Dict[str, Any]:
        """Formats the summary savings metrics for KPI display."""
        baseline_kwh = savings.get("baseline_cum_kwh", 0)
        ai_kwh = savings.get("ai_cum_kwh", 0)
        baseline_peak = savings.get("baseline_peak_kw", 0)
        ai_peak = savings.get("ai_peak_kw", 0)

        return {
            "energy": {
                "baseline": f"{baseline_kwh:.1f} kWh",
                "ai": f"{ai_kwh:.1f} kWh",
                "saved": f"{savings.get('kwh_saved_total', 0):.1f} kWh",
                "percent": f"{savings.get('kwh_savings_percent', 0):.1f}%",
                "status": "improved" if savings.get("kwh_savings_percent", 0) > 0 else "degraded"
            },
            "carbon": {
                "saved_kg": f"{savings.get('carbon_saved_kg', 0):.1f} kg CO₂e",
                "percent": f"{savings.get('carbon_savings_percent', 0):.1f}%",
                "status": "improved" if savings.get("carbon_savings_percent", 0) > 0 else "degraded"
            },
            "peak_demand": {
                "baseline_kw": f"{baseline_peak:.1f} kW",
                "ai_kw": f"{ai_peak:.1f} kW",
                "shaved_kw": f"{baseline_peak - ai_peak:.1f} kW",
                "percent": f"{((baseline_peak - ai_peak) / max(0.01, baseline_peak)) * 100:.1f}%",
                "status": "improved" if ai_peak < baseline_peak else "degraded"
            },
            "comfort": {
                "pmv_compliance": f"{savings.get('pmv_comfort_compliance_percent', 0):.1f}%",
                "status": "compliant" if savings.get("pmv_comfort_compliance_percent", 0) >= 90 else "warning"
            }
        }

    @staticmethod
    def format_hourly_comparison(history: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Formats hourly comparison data for table display."""
        rows = []
        for step in history:
            tel = step.get("telemetry", {})
            log = step.get("control_log", {})

            rows.append({
                "hour": f"{tel.get('hour', 0):.1f}",
                "outdoor_temp": f"{tel.get('outdoor', {}).get('temp', 0):.1f}°C",
                "baseline_kwh": f"{tel.get('baseline', {}).get('cum_kwh', 0):.1f}",
                "ai_kwh": f"{tel.get('ai', {}).get('cum_kwh', 0):.1f}",
                "savings_pct": f"{tel.get('savings', {}).get('percent_kwh', 0):.1f}%",
                "ai_pmv": f"{tel.get('ai', {}).get('pmv', 0):+.2f}",
                "cooling_sp": f"{log.get('ecm_applied', {}).get('cooling_setpoint', 24.0):.1f}°C",
                "strategy": log.get("reasoning", "")[:50]
            })

        return rows
