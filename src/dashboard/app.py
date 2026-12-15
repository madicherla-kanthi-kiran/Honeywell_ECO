"""
FastAPI Server for Eco-Loop Building Agents Quantitative Savings Dashboard.
Serves interactive real-time telemetry, closed-loop simulation controls,
MCP tool endpoints, database history queries, and WebSocket live updates.
"""

from collections import defaultdict, deque
import json
import logging
import math
import os
from pathlib import Path
import re
from threading import Lock
import time
from typing import Any, Deque, Dict, List, Optional, Tuple, Type

from fastapi import Body, FastAPI, HTTPException, Path as FastAPIPath, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..agent.cognitive_engine import CognitiveAgent
from ..mcp_server.building_mcp import BuildingMCPServer

logger = logging.getLogger(__name__)

RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
TOOL_NAME_PATTERN = re.compile(r"^[a-z0-9_]{1,64}$")
CSP_POLICY = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:;"


def _parse_allowed_origins() -> List[str]:
    raw = os.getenv("ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000")
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return origins or ["http://localhost:8000"]


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        return default


def error_response(
    status_code: int,
    code: str,
    message: str,
    headers: Optional[Dict[str, str]] = None,
) -> JSONResponse:
    """Returns a sanitized JSON error payload without leaking internal details."""
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
        headers=headers,
    )


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window HTTP rate limiter."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1, window_seconds)
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def is_allowed(self, client_key: str) -> Tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[client_key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, math.ceil(bucket[0] + self.window_seconds - now))
                return False, retry_after
            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


class TelemetryConnectionManager:
    """Manages active WebSocket clients subscribed to /ws/telemetry."""

    def __init__(self) -> None:
        self.active_connections: List[WebSocket] = []
        self._lock = Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        with self._lock:
            self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        with self._lock:
            if websocket in self.active_connections:
                self.active_connections.remove(websocket)

    async def broadcast_json(self, payload: Dict[str, Any]) -> None:
        with self._lock:
            targets = list(self.active_connections)
        stale: List[WebSocket] = []
        for conn in targets:
            try:
                await conn.send_json(payload)
            except Exception:
                stale.append(conn)
        for conn in stale:
            self.disconnect(conn)


# ==================== Strict Pydantic v2 Schemas ====================

class StrictBaseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AIControlsPayload(StrictBaseModel):
    cooling_setpoint: float = Field(default=24.0, ge=15.0, le=35.0)
    heating_setpoint: float = Field(default=21.0, ge=10.0, le=30.0)
    ventilation_rate: float = Field(default=0.6, ge=0.0, le=10.0)
    economizer_active: bool = False

    @model_validator(mode="after")
    def check_deadband(self) -> "AIControlsPayload":
        if self.cooling_setpoint < self.heating_setpoint + 0.5:
            raise ValueError("cooling_setpoint must exceed heating_setpoint by at least 0.5C")
        return self


class SimulationStepRequest(StrictBaseModel):
    minutes_delta: float = Field(default=15.0, gt=0.0, le=1440.0)
    ai_controls: Optional[AIControlsPayload] = None


class SimulationRunRequest(StrictBaseModel):
    duration_hours: float = Field(default=24.0, gt=0.0, le=168.0)
    step_minutes: float = Field(default=15.0, gt=0.0, le=60.0)


class EmptyPayload(StrictBaseModel):
    pass


class ParseIDFArgs(StrictBaseModel):
    idf_path: str = Field(default="models/baseline_building.idf", min_length=1, max_length=256)


class StreamSimulationStepArgs(StrictBaseModel):
    minutes_delta: float = Field(default=15.0, gt=0.0, le=1440.0)
    ai_controls: Optional[AIControlsPayload] = None


class ApplyECMControlsArgs(StrictBaseModel):
    cooling_setpoint: float = Field(..., ge=15.0, le=35.0)
    heating_setpoint: float = Field(..., ge=10.0, le=30.0)
    output_idf_path: str = Field(default="models/ai_optimized_building.idf", min_length=1, max_length=256)
    ventilation_rate: float = Field(default=0.6, ge=0.0, le=10.0)
    economizer_active: bool = False

    @model_validator(mode="after")
    def check_deadband(self) -> "ApplyECMControlsArgs":
        if self.cooling_setpoint < self.heating_setpoint + 0.5:
            raise ValueError("cooling_setpoint must exceed heating_setpoint by at least 0.5C")
        return self


class LogFileArgs(StrictBaseModel):
    err_filepath: str = Field(..., min_length=1, max_length=256)


class ReadWeatherArgs(StrictBaseModel):
    current_hour: float = Field(..., ge=0.0, le=24.0)
    forecast_hours: int = Field(default=4, ge=1, le=72)


class ReadPowerArgs(StrictBaseModel):
    include_history: bool = False


class ModifySetpointArgs(StrictBaseModel):
    cooling_setpoint: float = Field(..., ge=15.0, le=35.0)
    heating_setpoint: float = Field(..., ge=10.0, le=30.0)
    output_idf_path: str = Field(default="models/ai_optimized_building.idf", min_length=1, max_length=256)

    @model_validator(mode="after")
    def check_deadband(self) -> "ModifySetpointArgs":
        if self.cooling_setpoint < self.heating_setpoint + 0.5:
            raise ValueError("cooling_setpoint must exceed heating_setpoint by at least 0.5C")
        return self


class ValidateActionArgs(StrictBaseModel):
    cooling_setpoint: float = Field(..., ge=10.0, le=40.0)
    heating_setpoint: float = Field(..., ge=5.0, le=35.0)
    ventilation_rate: Optional[float] = Field(default=None, ge=0.0, le=20.0)
    current_zone_temp: Optional[float] = Field(default=None, ge=-20.0, le=60.0)
    current_pmv: Optional[float] = Field(default=None, ge=-5.0, le=5.0)
    occupancy: Optional[int] = Field(default=None, ge=0, le=10000)


class SaveResultsArgs(StrictBaseModel):
    output_path: str = Field(default="energyplus/ai_results.csv", min_length=1, max_length=256)


MCP_TOOL_SCHEMAS: Dict[str, Type[BaseModel]] = {
    "parse_idf_file": ParseIDFArgs,
    "stream_simulation_step": StreamSimulationStepArgs,
    "apply_ecm_controls": ApplyECMControlsArgs,
    "extract_simulation_logs": LogFileArgs,
    "evaluate_savings_metrics": EmptyPayload,
    "read_weather": ReadWeatherArgs,
    "read_power": ReadPowerArgs,
    "modify_setpoint": ModifySetpointArgs,
    "parse_logs": LogFileArgs,
    "validate_action": ValidateActionArgs,
    "read_temperature": EmptyPayload,
    "restart_simulation": EmptyPayload,
    "save_results": SaveResultsArgs,
}


# ==================== App Setup ====================

app = FastAPI(
    title="Eco-Loop Building Agents Dashboard",
    description="Autonomous Closed-Loop Building Energy Optimization Platform",
    version="2.0.0",
)

base_dir = Path(__file__).resolve().parent
templates_dir = base_dir / "templates"
static_dir = base_dir / "static"

templates_dir.mkdir(exist_ok=True)
static_dir.mkdir(exist_ok=True)

app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

project_root = base_dir.parent.parent
export_base_dir = (project_root / "energyplus").resolve()
idf_path = project_root / "models" / "baseline_building.idf"

app.state.rate_limiter = SlidingWindowRateLimiter(
    max_requests=_env_int("RATE_LIMIT_MAX_REQUESTS", 120),
    window_seconds=_env_int("RATE_LIMIT_WINDOW_SECONDS", 60),
)
ws_manager = TelemetryConnectionManager()

try:
    mcp_server: Optional[BuildingMCPServer] = BuildingMCPServer(idf_path=str(idf_path))
    agent: Optional[CognitiveAgent] = CognitiveAgent(mcp_server=mcp_server)
except Exception:
    mcp_server = None
    agent = None
    logger.exception("Could not initialize MCP Server or Cognitive Agent")

_db = None


def _get_db():
    global _db
    if _db is None:
        try:
            from database.history import SimulationDB
            _db = SimulationDB()
        except Exception:
            logger.exception("Failed to initialize SimulationDB")
            _db = None
    return _db


def _validate_run_id(run_id: str) -> str:
    if not RUN_ID_PATTERN.fullmatch(run_id):
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_RUN_ID", "message": "Invalid run_id format."},
        )
    return run_id


def _resolve_safe_path(raw_path: str, allowed_dir: Path) -> Path:
    if "\x00" in raw_path:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_PATH", "message": "Invalid path."},
        )
    candidate_input = Path(raw_path)
    if candidate_input.is_absolute():
        resolved = candidate_input.resolve()
    else:
        resolved = (allowed_dir / candidate_input).resolve()

    allowed_resolved = allowed_dir.resolve()
    if not resolved.is_relative_to(allowed_resolved):
        raise HTTPException(
            status_code=400,
            detail={"code": "PATH_TRAVERSAL_BLOCKED", "message": "Path must remain inside project workspace."},
        )
    return resolved


def _sanitize_tool_paths(validated: Dict[str, Any]) -> Dict[str, Any]:
    path_fields = ("idf_path", "output_idf_path", "err_filepath", "output_path")
    cleaned = dict(validated)
    for field in path_fields:
        if field in cleaned and isinstance(cleaned[field], str):
            safe = _resolve_safe_path(cleaned[field], project_root)
            cleaned[field] = str(safe)
    return cleaned


def _get_allowed_tool_names() -> set:
    if not mcp_server:
        return set()
    return {tool["name"] for tool in mcp_server.get_tool_definitions() if isinstance(tool, dict) and "name" in tool}


# ==================== Exception Handlers ====================

@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    if isinstance(exc.detail, dict) and "code" in exc.detail and "message" in exc.detail:
        return error_response(exc.status_code, str(exc.detail["code"]), str(exc.detail["message"]))
    if exc.status_code >= 500:
        return error_response(exc.status_code, "INTERNAL_SERVER_ERROR", "An internal server error occurred.")
    message = exc.detail if isinstance(exc.detail, str) else "Request error."
    return error_response(exc.status_code, f"HTTP_{exc.status_code}", message)


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(_request: Request, _exc: RequestValidationError) -> JSONResponse:
    return error_response(422, "VALIDATION_ERROR", "Invalid request payload or parameters.")


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
    logger.exception("Unhandled exception while processing HTTP request")
    return error_response(500, "INTERNAL_SERVER_ERROR", "An internal server error occurred.")


# ==================== Middlewares ====================

@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/"):
        limiter: SlidingWindowRateLimiter = request.app.state.rate_limiter
        client_host = request.client.host if request.client else "unknown"
        allowed, retry_after = limiter.is_allowed(client_host)
        if not allowed:
            return error_response(
                status_code=429,
                code="RATE_LIMIT_EXCEEDED",
                message="Too many requests. Please retry later.",
                headers={"Retry-After": str(retry_after)},
            )
    return await call_next(request)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = CSP_POLICY
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


# ==================== Routes ====================

@app.get("/", response_class=HTMLResponse)
async def get_dashboard():
    """Renders the main Quantitative Savings Dashboard."""
    try:
        template_path = templates_dir / "index.html"
        if not template_path.exists():
            return error_response(404, "TEMPLATE_NOT_FOUND", "Dashboard template is unavailable.")
        with open(template_path, "r", encoding="utf-8") as f:
            html_content = f.read()
        return HTMLResponse(content=html_content)
    except Exception:
        logger.exception("Failed to render dashboard template")
        return error_response(500, "INTERNAL_SERVER_ERROR", "Failed to load dashboard.")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return JSONResponse(
        content={
            "status": "healthy",
            "mcp_ready": mcp_server is not None and agent is not None,
        }
    )


@app.get("/api/mcp/tools")
async def get_mcp_tools():
    """Returns JSON-RPC definitions of available MCP tools."""
    if not mcp_server:
        return error_response(503, "MCP_UNAVAILABLE", "MCP Server is not initialized.")
    try:
        return JSONResponse(content={"tools": mcp_server.get_tool_definitions()})
    except Exception:
        logger.exception("Failed to retrieve MCP tool definitions")
        return error_response(500, "INTERNAL_SERVER_ERROR", "Unable to retrieve MCP tools.")


@app.post("/api/mcp/tool/{tool_name}")
async def execute_mcp_tool(tool_name: str, request: Request):
    """Executes an allowlisted MCP tool by name with strict Pydantic v2 validation."""
    if not mcp_server:
        return error_response(503, "MCP_UNAVAILABLE", "MCP Server is not initialized.")

    allowed_tools = _get_allowed_tool_names()
    if not TOOL_NAME_PATTERN.fullmatch(tool_name) or tool_name not in allowed_tools:
        return error_response(404, "UNKNOWN_MCP_TOOL", "Requested MCP tool is not registered.")

    schema_cls = MCP_TOOL_SCHEMAS.get(tool_name)
    if schema_cls is None:
        return error_response(404, "UNKNOWN_MCP_TOOL", "Requested MCP tool has no registered schema.")

    raw_bytes = await request.body()
    if not raw_bytes.strip():
        raw_payload: Any = {}
    else:
        try:
            raw_payload = json.loads(raw_bytes)
        except json.JSONDecodeError:
            return error_response(400, "INVALID_JSON", "Request body must be valid JSON.")

    if not isinstance(raw_payload, dict):
        return error_response(422, "VALIDATION_ERROR", "Request payload must be a JSON object.")

    try:
        validated_model = schema_cls.model_validate(raw_payload)
    except ValidationError:
        return error_response(422, "VALIDATION_ERROR", "Invalid tool arguments.")

    safe_args = _sanitize_tool_paths(validated_model.model_dump(exclude_none=True))

    try:
        result = mcp_server.execute_tool(tool_name, safe_args)
        return JSONResponse(content=result)
    except HTTPException:
        raise
    except Exception:
        logger.exception("MCP tool execution failed for tool=%s", tool_name)
        return error_response(500, "TOOL_EXECUTION_ERROR", "MCP tool execution failed.")


@app.post("/api/simulation/reset")
async def reset_simulation(payload: Optional[EmptyPayload] = Body(default=None)):
    """Resets simulation and agent state."""
    _ = payload
    if not mcp_server or not agent:
        return error_response(503, "SIMULATION_UNAVAILABLE", "Simulation engine is not initialized.")
    try:
        mcp_server.simulator.reset()
        agent.reasoning_log = []
        return JSONResponse(content={"status": "RESET_SUCCESS"})
    except Exception:
        logger.exception("Failed to reset simulation")
        return error_response(500, "INTERNAL_SERVER_ERROR", "Failed to reset simulation.")


@app.post("/api/simulation/step")
async def run_step(payload: Optional[SimulationStepRequest] = Body(default=None)):
    """Advances simulation by 1 timestep with closed-loop AI control."""
    if not mcp_server or not agent:
        return error_response(503, "SIMULATION_UNAVAILABLE", "Simulation engine is not initialized.")
    req = payload or SimulationStepRequest()
    try:
        ai_controls = req.ai_controls.model_dump() if req.ai_controls else None
        sim_data = mcp_server.stream_simulation_step(
            minutes_delta=req.minutes_delta,
            ai_controls=ai_controls,
        )
        telemetry = sim_data["telemetry"]
        control_log = agent.evaluate_and_control_step(telemetry)
        savings_data = mcp_server.evaluate_savings_metrics()
        savings = savings_data.get("metrics", {})

        response_payload = {
            "telemetry": telemetry,
            "control_log": control_log,
            "savings": savings,
        }
        await ws_manager.broadcast_json({"type": "telemetry", **response_payload})
        return JSONResponse(content=response_payload)
    except Exception:
        logger.exception("Simulation step failed")
        return error_response(500, "INTERNAL_SERVER_ERROR", "Simulation step failed.")


@app.post("/api/simulation/run_full_day")
async def run_full_day(payload: Optional[SimulationRunRequest] = Body(default=None)):
    """Executes a full closed-loop simulation run (default 24h = 96 x 15-min steps)."""
    if not mcp_server or not agent:
        return error_response(503, "SIMULATION_UNAVAILABLE", "Simulation engine is not initialized.")
    req = payload or SimulationRunRequest()
    total_steps = max(1, int((req.duration_hours * 60.0) / req.step_minutes))
    try:
        mcp_server.simulator.reset()
        agent.reasoning_log = []

        db = _get_db()
        run_id = None
        if db:
            run_id = db.create_run(
                duration_hours=req.duration_hours,
                idf_path="models/baseline_building.idf",
            )

        full_history = []
        for step_idx in range(total_steps):
            sim_data = mcp_server.stream_simulation_step(minutes_delta=req.step_minutes)
            telemetry = sim_data["telemetry"]
            control_log = agent.evaluate_and_control_step(telemetry)

            if db and run_id:
                db.log_sensor_reading(run_id, step_idx, telemetry)
                db.log_control_action(run_id, step_idx, control_log)

            full_history.append({"telemetry": telemetry, "control_log": control_log})

        if db and run_id:
            db.complete_run(run_id, total_steps)

        savings = mcp_server.evaluate_savings_metrics().get("metrics", {})
        building_info = mcp_server.parse_idf_file().get("building_info", {})

        return JSONResponse(
            content={
                "status": "FULL_DAY_COMPLETE",
                "run_id": run_id,
                "building_info": building_info,
                "summary_savings": savings,
                "history": full_history,
                "agent_logs": agent.reasoning_log,
            }
        )
    except Exception:
        logger.exception("Full-day simulation failed")
        return error_response(500, "INTERNAL_SERVER_ERROR", "Full-day simulation failed.")


@app.get("/api/database/history")
async def get_database_history():
    """Returns all simulation runs from the database."""
    db = _get_db()
    if not db:
        return JSONResponse(content={"status": "DB_UNAVAILABLE", "runs": []})
    try:
        runs = db.get_all_runs()
        return JSONResponse(content={"status": "SUCCESS", "runs": runs})
    except Exception:
        logger.exception("Database history query failed")
        return error_response(500, "INTERNAL_SERVER_ERROR", "Unable to query simulation history.")


@app.get("/api/database/run/{run_id}")
async def get_run_history(run_id: str):
    """Returns sensor reading history for a validated run_id."""
    validated_run_id = _validate_run_id(run_id)
    db = _get_db()
    if not db:
        return JSONResponse(content={"status": "DB_UNAVAILABLE", "history": []})
    try:
        history = db.get_history(validated_run_id)
        return JSONResponse(content={"status": "SUCCESS", "history": history})
    except Exception:
        logger.exception("Database run query failed")
        return error_response(500, "INTERNAL_SERVER_ERROR", "Unable to query simulation run.")


@app.post("/api/database/export/{run_id}")
async def export_run_csv(run_id: str):
    """Exports a validated run's data to CSV inside the energyplus directory."""
    validated_run_id = _validate_run_id(run_id)
    db = _get_db()
    if not db:
        return JSONResponse(content={"status": "DB_UNAVAILABLE"})

    export_base_dir.mkdir(parents=True, exist_ok=True)
    safe_output = _resolve_safe_path(f"run_{validated_run_id}_results.csv", export_base_dir)
    try:
        db.export_csv(validated_run_id, str(safe_output))
        relative_path = str(safe_output.relative_to(project_root.resolve())).replace("\\", "/")
        return JSONResponse(content={"status": "EXPORTED", "path": relative_path})
    except Exception:
        logger.exception("CSV export failed")
        return error_response(500, "INTERNAL_SERVER_ERROR", "Unable to export run data.")


@app.get("/api/building/info")
async def get_building_info():
    """Returns parsed building model information."""
    if not mcp_server:
        return error_response(503, "MCP_UNAVAILABLE", "MCP Server is not initialized.")
    try:
        return JSONResponse(content=mcp_server.parse_idf_file())
    except Exception:
        logger.exception("Failed to parse building model info")
        return error_response(500, "INTERNAL_SERVER_ERROR", "Unable to load building info.")


@app.get("/api/weather/{hour}")
async def get_weather_forecast(hour: float = FastAPIPath(..., ge=0.0, le=24.0)):
    """Returns weather forecast for the given hour (0..24)."""
    if not mcp_server:
        return error_response(503, "MCP_UNAVAILABLE", "MCP Server is not initialized.")
    try:
        return JSONResponse(content=mcp_server.read_weather(hour))
    except Exception:
        logger.exception("Weather forecast query failed")
        return error_response(500, "INTERNAL_SERVER_ERROR", "Unable to load weather forecast.")


@app.get("/api/energy")
async def get_energy_metrics():
    """Returns current energy metrics."""
    if not mcp_server:
        return error_response(503, "MCP_UNAVAILABLE", "MCP Server is not initialized.")
    try:
        return JSONResponse(content=mcp_server.read_power(include_history=True))
    except Exception:
        logger.exception("Energy metrics query failed")
        return error_response(500, "INTERNAL_SERVER_ERROR", "Unable to load energy metrics.")


@app.websocket("/ws/telemetry")
async def websocket_telemetry(websocket: WebSocket):
    """WebSocket stream for live closed-loop simulation telemetry updates."""
    await ws_manager.connect(websocket)
    if not mcp_server or not agent:
        await websocket.send_json({
            "type": "error",
            "error": {"code": "SIMULATION_UNAVAILABLE", "message": "Simulation engine is not initialized."},
        })
        ws_manager.disconnect(websocket)
        await websocket.close(code=1011)
        return

    try:
        latest = mcp_server.simulator.history[-1] if mcp_server.simulator.history else None
        savings = mcp_server.evaluate_savings_metrics().get("metrics", {})
        await websocket.send_json({
            "type": "snapshot",
            "telemetry": latest,
            "savings": savings,
            "tools_count": len(mcp_server.get_tool_definitions()),
        })

        while True:
            raw_text = await websocket.receive_text()
            try:
                msg = json.loads(raw_text)
            except json.JSONDecodeError:
                await websocket.send_json({
                    "type": "error",
                    "error": {"code": "INVALID_JSON", "message": "WebSocket message must be valid JSON."},
                })
                continue

            if not isinstance(msg, dict):
                await websocket.send_json({
                    "type": "error",
                    "error": {"code": "INVALID_WS_MESSAGE", "message": "Payload must be a JSON object."},
                })
                continue

            action = msg.get("action")
            if action == "ping":
                await websocket.send_json({"type": "pong"})
            elif action == "status":
                latest = mcp_server.simulator.history[-1] if mcp_server.simulator.history else None
                savings = mcp_server.evaluate_savings_metrics().get("metrics", {})
                await websocket.send_json({"type": "snapshot", "telemetry": latest, "savings": savings})
            elif action == "reset":
                mcp_server.simulator.reset()
                agent.reasoning_log = []
                await websocket.send_json({"type": "reset", "status": "RESET_SUCCESS"})
            elif action == "step":
                try:
                    step_req = SimulationStepRequest.model_validate(
                        {k: v for k, v in msg.items() if k != "action"}
                    )
                except ValidationError:
                    await websocket.send_json({
                        "type": "error",
                        "error": {"code": "VALIDATION_ERROR", "message": "Invalid step parameters."},
                    })
                    continue

                ai_controls = step_req.ai_controls.model_dump() if step_req.ai_controls else None
                sim_data = mcp_server.stream_simulation_step(
                    minutes_delta=step_req.minutes_delta,
                    ai_controls=ai_controls,
                )
                telemetry = sim_data["telemetry"]
                control_log = agent.evaluate_and_control_step(telemetry)
                savings = mcp_server.evaluate_savings_metrics().get("metrics", {})
                await websocket.send_json({
                    "type": "telemetry",
                    "telemetry": telemetry,
                    "control_log": control_log,
                    "savings": savings,
                })
            else:
                await websocket.send_json({
                    "type": "error",
                    "error": {"code": "UNKNOWN_ACTION", "message": "Unsupported WebSocket action."},
                })
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        logger.exception("WebSocket telemetry error")
        ws_manager.disconnect(websocket)
