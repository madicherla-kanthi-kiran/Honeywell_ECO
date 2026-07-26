"""
Chart Generation Utilities.
Server-side chart data formatting for the dashboard.
Provides structured datasets for Chart.js consumption.
"""

from typing import Dict, Any, List


class ChartDataFormatter:
    """Formats simulation history into chart-ready datasets."""

    @staticmethod
    def format_power_chart(history: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Formats power demand comparison chart data."""
        return {
            "labels": [f"H{s['telemetry']['hour']:.1f}" for s in history],
            "datasets": [
                {
                    "label": "Baseline Power (kW)",
                    "data": [s["telemetry"]["baseline"]["power_kw"] for s in history],
                    "borderColor": "#f43f5e"
                },
                {
                    "label": "AI Power (kW)",
                    "data": [s["telemetry"]["ai"]["power_kw"] for s in history],
                    "borderColor": "#10b981"
                }
            ]
        }

    @staticmethod
    def format_temperature_chart(history: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Formats temperature and setpoint chart data."""
        return {
            "labels": [f"H{s['telemetry']['hour']:.1f}" for s in history],
            "datasets": [
                {
                    "label": "Outdoor Temp (°C)",
                    "data": [s["telemetry"]["outdoor"]["temp"] for s in history]
                },
                {
                    "label": "Baseline Zone Temp (°C)",
                    "data": [s["telemetry"]["baseline"]["temp"] for s in history]
                },
                {
                    "label": "AI Zone Temp (°C)",
                    "data": [s["telemetry"]["ai"]["temp"] for s in history]
                },
                {
                    "label": "AI Cooling Setpoint (°C)",
                    "data": [s["telemetry"]["ai"]["cooling_sp"] for s in history]
                }
            ]
        }

    @staticmethod
    def format_pmv_chart(history: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Formats PMV comfort index chart data."""
        return {
            "labels": [f"H{s['telemetry']['hour']:.1f}" for s in history],
            "datasets": [
                {
                    "label": "AI PMV",
                    "data": [s["telemetry"]["ai"]["pmv"] for s in history]
                },
                {
                    "label": "Baseline PMV",
                    "data": [s["telemetry"]["baseline"]["pmv"] for s in history]
                },
                {
                    "label": "Upper Limit (+0.5)",
                    "data": [0.5] * len(history)
                },
                {
                    "label": "Lower Limit (-0.5)",
                    "data": [-0.5] * len(history)
                }
            ]
        }

    @staticmethod
    def format_carbon_chart(history: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Formats carbon intensity and cumulative emissions chart."""
        return {
            "labels": [f"H{s['telemetry']['hour']:.1f}" for s in history],
            "datasets": [
                {
                    "label": "Grid Carbon (gCO2/kWh)",
                    "data": [s["telemetry"]["outdoor"]["carbon_intensity_g_kwh"] for s in history]
                },
                {
                    "label": "Baseline Cum. Carbon (kg)",
                    "data": [s["telemetry"]["baseline"]["cum_carbon_kg"] for s in history]
                },
                {
                    "label": "AI Cum. Carbon (kg)",
                    "data": [s["telemetry"]["ai"]["cum_carbon_kg"] for s in history]
                }
            ]
        }

    @staticmethod
    def format_co2_iaq_chart(history: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Formats CO2 indoor air quality chart data."""
        return {
            "labels": [f"H{s['telemetry']['hour']:.1f}" for s in history],
            "datasets": [
                {
                    "label": "Baseline CO₂ (ppm)",
                    "data": [s["telemetry"]["baseline"]["co2"] for s in history]
                },
                {
                    "label": "AI CO₂ (ppm)",
                    "data": [s["telemetry"]["ai"]["co2"] for s in history]
                },
                {
                    "label": "Limit (800 ppm)",
                    "data": [800] * len(history)
                }
            ]
        }

    @staticmethod
    def format_energy_bar_chart(savings: Dict[str, Any]) -> Dict[str, Any]:
        """Formats energy savings comparison bar chart."""
        return {
            "labels": ["Total kWh", "Peak kW", "Carbon (kg CO₂)"],
            "datasets": [
                {
                    "label": "Baseline",
                    "data": [
                        savings.get("baseline_cum_kwh", 0),
                        savings.get("baseline_peak_kw", 0),
                        savings.get("baseline_cum_kwh", 0) * 0.4  # Approximate
                    ],
                    "backgroundColor": "#f43f5e"
                },
                {
                    "label": "AI Optimized",
                    "data": [
                        savings.get("ai_cum_kwh", 0),
                        savings.get("ai_peak_kw", 0),
                        savings.get("ai_cum_kwh", 0) * 0.4
                    ],
                    "backgroundColor": "#10b981"
                }
            ]
        }
