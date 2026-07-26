"""
Eco-Loop Building Agents - Single-Command Demonstration Launcher.
Runs complete 24-hour autonomous closed-loop simulation with database persistence
and launches the quantitative web dashboard.
"""

import os
import sys
import socket
import uvicorn
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

# Add root directory to PATH
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.mcp_server.building_mcp import BuildingMCPServer
from src.agent.cognitive_engine import CognitiveAgent
from database.history import SimulationDB

console = Console(force_terminal=True)


def run_cli_demo():
    """Runs a 24-hour console simulation demo with database persistence and rich progress outputs."""
    console.print(Panel.fit(
        "[bold green]ECO-LOOP BUILDING AGENTS[/bold green]\n"
        "[cyan]Autonomous Physical AI Closed-Loop Control Platform v2.0[/cyan]\n"
        "[dim]Model Context Protocol (MCP) + EnergyPlus API Bridge[/dim]\n"
        "[dim]13 MCP Tools | SQLite Persistence | Multi-Objective Optimization[/dim]",
        border_style="green"
    ))

    mcp_server = BuildingMCPServer(idf_path="models/baseline_building.idf")
    agent = CognitiveAgent(mcp_server=mcp_server)
    db = SimulationDB()

    # Show registered MCP tools
    tools = mcp_server.get_tool_definitions()
    console.print(f"\n[dim]MCP Tools Registered: {len(tools)}[/dim]")
    for tool in tools:
        console.print(f"  [cyan]•[/cyan] {tool['name']}: [dim]{tool['description'][:60]}...[/dim]")

    console.print("\n[bold yellow]▸ Starting 24-Hour Closed-Loop Simulation...[/bold yellow]\n")

    # Create database run
    run_id = db.create_run(duration_hours=24.0, idf_path="models/baseline_building.idf")

    table = Table(title="Live Telemetry & Forward Control Injections")
    table.add_column("Hour", justify="center", style="cyan")
    table.add_column("Outdoor °C", justify="right", style="yellow")
    table.add_column("Carbon g/kWh", justify="right", style="magenta")
    table.add_column("Occupants", justify="right", style="blue")
    table.add_column("Baseline kWh", justify="right", style="red")
    table.add_column("AI kWh", justify="right", style="green")
    table.add_column("Cool SP °C", justify="center", style="blue")
    table.add_column("AI PMV", justify="center", style="green")
    table.add_column("Savings %", justify="right", style="bold green")
    table.add_column("ECM Strategy", style="dim")

    for step_idx in range(96):  # 24 hours * 4 steps/hr
        sim_data = mcp_server.stream_simulation_step(minutes_delta=15.0)
        telemetry = sim_data["telemetry"]
        log_entry = agent.evaluate_and_control_step(telemetry)

        # Log to database
        db.log_sensor_reading(run_id, step_idx, telemetry)
        db.log_control_action(run_id, step_idx, log_entry)

        # Print every 2 hours
        if int(telemetry["minute"]) % 120 == 0:
            savings_pct = telemetry["savings"]["percent_kwh"]
            table.add_row(
                f"{telemetry['hour']:02.1f}",
                f"{telemetry['outdoor']['temp']:.1f}",
                f"{telemetry['outdoor']['carbon_intensity_g_kwh']:.0f}",
                f"{telemetry.get('occupants', 0)}",
                f"{telemetry['baseline']['cum_kwh']:.1f}",
                f"{telemetry['ai']['cum_kwh']:.1f}",
                f"{log_entry['ecm_applied']['cooling_setpoint']:.1f}",
                f"{telemetry['ai']['pmv']:+.2f}",
                f"{savings_pct:.1f}%",
                log_entry['reasoning'][:40] + "..."
            )

    # Mark run complete
    db.complete_run(run_id, 96)

    console.print(table)

    # Print final savings report
    savings = mcp_server.evaluate_savings_metrics()["metrics"]
    console.print()
    console.print(Panel(
        f"[bold white]FINAL QUANTITATIVE SAVINGS SUMMARY[/bold white]\n\n"
        f"• Total Baseline Energy: [red]{savings['baseline_cum_kwh']} kWh[/red]\n"
        f"• Total AI-Optimized Energy: [green]{savings['ai_cum_kwh']} kWh[/green]\n"
        f"• Net Energy Savings: [bold green]{savings['kwh_savings_percent']}%[/bold green] ({savings['kwh_saved_total']} kWh)\n"
        f"• Carbon Emissions Reduced: [bold cyan]{savings['carbon_savings_percent']}%[/bold cyan] ({savings['carbon_saved_kg']} kg CO₂e)\n"
        f"• Peak Demand: Baseline {savings['baseline_peak_kw']} kW → AI {savings['ai_peak_kw']} kW\n"
        f"• ASHRAE 55 Thermal Comfort Compliance: [bold green]{savings['pmv_comfort_compliance_percent']}%[/bold green]\n"
        f"• MCP Tools Used: [bold]{len(tools)}[/bold] endpoints\n"
        f"• Agent Mode: [bold]{'LLM + Rules Hybrid' if any(l.get('llm_used') for l in agent.reasoning_log) else 'Domain Physics Rules'}[/bold]\n"
        f"• Database Run ID: [bold cyan]{run_id}[/bold cyan]\n",
        title="[bold green]Proof of Concept Result[/bold green]",
        border_style="green"
    ))

    # Export CSV
    db.export_csv(run_id, "energyplus/ai_results.csv")
    console.print(f"[dim]Results saved to database and exported to energyplus/ai_results.csv[/dim]")


def find_available_port(start_port: int = 8000, max_tries: int = 20) -> int:
    """Finds an open TCP port starting from start_port."""
    for p in range(start_port, start_port + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("0.0.0.0", p))
                return p
            except OSError:
                continue
    return start_port


if __name__ == "__main__":
    run_cli_demo()
    
    port = find_available_port(8000)
    console.print(f"\n[bold cyan]▸ Launching Web Dashboard at http://localhost:{port}[/bold cyan]\n")
    uvicorn.run("src.dashboard.app:app", host="0.0.0.0", port=port, reload=False)
