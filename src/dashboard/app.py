"""
FastAPI Server for Eco-Loop Building Agents Quantitative Savings Dashboard.
Serves interactive real-time telemetry, closed-loop simulation controls,
MCP tool endpoints, and database history queries.
"""

import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from ..mcp_server.building_mcp import BuildingMCPServer
from ..agent.cognitive_engine import CognitiveAgent

app = FastAPI(
    title="Eco-Loop Building Agents Dashboard",
    description="Autonomous Closed-Loop Building Energy Optimization Platform",
    version="2.0.0"
)

# Setup directories
base_dir = Path(__file__).parent
templates_dir = base_dir / "templates"
static_dir = base_dir / "static"

templates_dir.mkdir(exist_ok=True)
static_dir.mkdir(exist_ok=True)

app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Get project root directory
project_root = Path(__file__).parent.parent.parent
idf_path = project_root / "models" / "baseline_building.idf"

# Initialize MCP Server & Cognitive Agent
try:
    mcp_server = BuildingMCPServer(idf_path=str(idf_path))
    agent = CognitiveAgent(mcp_server=mcp_server)
except Exception as e:
    # Fallback if initialization fails
    mcp_server = None
    agent = None
    print(f"Warning: Could not initialize MCP Server: {e}")

# Database (lazy-loaded to avoid issues if DB not initialized)
_db = None

def _get_db():
    global _db
    if _db is None:
        try:
            from database.history import SimulationDB
            _db = SimulationDB()
        except Exception:
            _db = None
    return _db


@app.get("/", response_class=HTMLResponse)
async def get_dashboard():
    """Renders the main Quantitative Savings Dashboard."""
    try:
        template_path = templates_dir / "index.html"
        if not template_path.exists():
            return HTMLResponse(f"<h1>Template Not Found</h1><p>{template_path}</p>", status_code=404)
        
        # Read and return HTML directly
        with open(template_path, "r", encoding="utf-8") as f:
            html_content = f.read()
        return HTMLResponse(content=html_content)
    except Exception as e:
        import traceback
        error_msg = f"<h1>Dashboard Error</h1><pre>{traceback.format_exc()}</pre>"
        return HTMLResponse(error_msg, status_code=500)


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return JSONResponse(content={"status": "healthy", "templates_dir": str(templates_dir)})


@app.get("/api/mcp/tools")
async def get_mcp_tools():
    """Returns JSON-RPC definitions of available MCP tools."""
    if not mcp_server:
        return JSONResponse(content={"error": "MCP Server not initialized"}, status_code=503)
    try:
        return JSONResponse(content={"tools": mcp_server.get_tool_definitions()})
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=500)


@app.post("/api/mcp/tool/{tool_name}")
async def execute_mcp_tool(tool_name: str, request: Request):
    """Executes a specific MCP tool by name with provided arguments."""
    if not mcp_server:
        return JSONResponse(content={"error": "MCP Server not initialized"}, status_code=503)
    try:
        body = await request.json()
    except Exception:
        body = {}
    try:
        result = mcp_server.execute_tool(tool_name, body)
        return JSONResponse(content=result)
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=500)


@app.post("/api/simulation/reset")
async def reset_simulation():
    """Resets simulation and agent state."""
    if not mcp_server or not agent:
        return JSONResponse(content={"error": "Simulation not initialized"}, status_code=503)
    try:
        mcp_server.simulator.reset()
        agent.reasoning_log = []
        return JSONResponse(content={"status": "RESET_SUCCESS"})
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=500)


@app.post("/api/simulation/step")
async def run_step():
    """Advances simulation by 1 timestep (15 min) with closed-loop AI control."""
    if not mcp_server or not agent:
        return JSONResponse(content={"error": "Simulation not initialized"}, status_code=503)
    try:
        sim_data = mcp_server.stream_simulation_step(minutes_delta=15.0)
        telemetry = sim_data["telemetry"]
        control_log = agent.evaluate_and_control_step(telemetry)
        savings_data = mcp_server.evaluate_savings_metrics()

        return JSONResponse(content={
            "telemetry": telemetry,
            "control_log": control_log,
            "savings": savings_data.get("metrics", {})
        })
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=500)


@app.post("/api/simulation/run_full_day")
async def run_full_day():
    """Executes an entire 24-hour closed-loop simulation run (96 timesteps)."""
    if not mcp_server or not agent:
        return JSONResponse(content={"error": "Simulation not initialized"}, status_code=503)
    try:
        mcp_server.simulator.reset()
        agent.reasoning_log = []

        # Create database run record
        db = _get_db()
        run_id = None
        if db:
            run_id = db.create_run(duration_hours=24.0, idf_path="models/baseline_building.idf")

        full_history = []
        for step_idx in range(96):
            sim_data = mcp_server.stream_simulation_step(minutes_delta=15.0)
            telemetry = sim_data["telemetry"]
            control_log = agent.evaluate_and_control_step(telemetry)

            # Log to database
            if db and run_id:
                db.log_sensor_reading(run_id, step_idx, telemetry)
                db.log_control_action(run_id, step_idx, control_log)

            full_history.append({
                "telemetry": telemetry,
                "control_log": control_log
            })

        # Mark complete
        if db and run_id:
            db.complete_run(run_id, 96)

        savings = mcp_server.evaluate_savings_metrics().get("metrics", {})
        building_info = mcp_server.parse_idf_file().get("building_info", {})

        return JSONResponse(content={
            "status": "FULL_DAY_COMPLETE",
            "run_id": run_id,
            "building_info": building_info,
            "summary_savings": savings,
            "history": full_history,
            "agent_logs": agent.reasoning_log
        })
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=500)


@app.get("/api/database/history")
async def get_database_history():
    """Returns all simulation runs from the database."""
    db = _get_db()
    if not db:
        return JSONResponse(content={"status": "DB_UNAVAILABLE", "runs": []})
    runs = db.get_all_runs()
    return JSONResponse(content={"status": "SUCCESS", "runs": runs})


@app.get("/api/database/run/{run_id}")
async def get_run_history(run_id: str):
    """Returns sensor reading history for a specific run."""
    db = _get_db()
    if not db:
        return JSONResponse(content={"status": "DB_UNAVAILABLE"})
    history = db.get_history(run_id)
    return JSONResponse(content={"status": "SUCCESS", "history": history})


@app.post("/api/database/export/{run_id}")
async def export_run_csv(run_id: str):
    """Exports a run's data to CSV."""
    db = _get_db()
    if not db:
        return JSONResponse(content={"status": "DB_UNAVAILABLE"})
    output_path = f"energyplus/run_{run_id}_results.csv"
    db.export_csv(run_id, output_path)
    return JSONResponse(content={"status": "EXPORTED", "path": output_path})


@app.get("/api/building/info")
async def get_building_info():
    """Returns parsed building model information."""
    if not mcp_server:
        return JSONResponse(content={"error": "MCP Server not initialized"}, status_code=503)
    try:
        return JSONResponse(content=mcp_server.parse_idf_file())
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=500)


@app.get("/api/weather/{hour}")
async def get_weather_forecast(hour: float):
    """Returns weather forecast for the given hour."""
    if not mcp_server:
        return JSONResponse(content={"error": "MCP Server not initialized"}, status_code=503)
    try:
        return JSONResponse(content=mcp_server.read_weather(hour))
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=500)


@app.get("/api/energy")
async def get_energy_metrics():
    """Returns current energy metrics."""
    if not mcp_server:
        return JSONResponse(content={"error": "MCP Server not initialized"}, status_code=503)
    try:
        return JSONResponse(content=mcp_server.read_power(include_history=True))
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=500)
