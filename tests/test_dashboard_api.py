"""
API and security tests for the Eco-Loop FastAPI Dashboard.
"""

import importlib
import pytest
from fastapi.testclient import TestClient

dashboard_app_module = importlib.import_module("src.dashboard.app")


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    """Ensure a clean sliding-window rate limiter before and after each test."""
    original_limiter = dashboard_app_module.app.state.rate_limiter
    dashboard_app_module.app.state.rate_limiter = dashboard_app_module.SlidingWindowRateLimiter(
        max_requests=120,
        window_seconds=60,
    )
    yield
    dashboard_app_module.app.state.rate_limiter = original_limiter


@pytest.fixture
def client():
    return TestClient(dashboard_app_module.app, raise_server_exceptions=False)


def test_health_and_security_headers(client):
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "healthy"
    assert body["mcp_ready"] is True

    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"
    assert res.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert res.headers["content-security-policy"] == (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:;"
    )


def test_dashboard_html_is_csp_safe_and_static_assets_serve(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.text
    assert "/static/css/dashboard.css" in html
    assert "/static/js/dashboard.js" in html
    assert "<style>" not in html
    assert "<script>" not in html
    assert "onclick=" not in html
    assert "cdn.jsdelivr.net" not in html
    assert "cdnjs.cloudflare.com" not in html

    css_res = client.get("/static/css/dashboard.css")
    assert css_res.status_code == 200
    js_res = client.get("/static/js/dashboard.js")
    assert js_res.status_code == 200


def test_get_mcp_tools(client):
    res = client.get("/api/mcp/tools")
    assert res.status_code == 200
    tools = res.json()["tools"]
    names = {t["name"] for t in tools}
    assert len(tools) == 13
    assert "apply_ecm_controls" in names
    assert "read_weather" in names


def test_mcp_tool_unknown_rejected(client):
    res = client.post("/api/mcp/tool/nonexistent_tool", json={})
    assert res.status_code in (400, 404)
    body = res.json()
    assert body["error"]["code"] == "UNKNOWN_MCP_TOOL"


def test_mcp_tool_pydantic_validation_and_path_traversal(client):
    # Extra field forbidden
    res_extra = client.post(
        "/api/mcp/tool/read_weather",
        json={"current_hour": 12.0, "unexpected_field": "bad"},
    )
    assert res_extra.status_code == 422
    assert res_extra.json()["error"]["code"] == "VALIDATION_ERROR"

    # Out-of-range hour
    res_range = client.post("/api/mcp/tool/read_weather", json={"current_hour": 99.0})
    assert res_range.status_code == 422

    # Path traversal inside tool argument blocked
    res_path = client.post(
        "/api/mcp/tool/parse_idf_file",
        json={"idf_path": "../../etc/passwd"},
    )
    assert res_path.status_code == 400
    assert res_path.json()["error"]["code"] == "PATH_TRAVERSAL_BLOCKED"

    # Valid tool call works
    res_ok = client.post("/api/mcp/tool/read_weather", json={"current_hour": 14.0, "forecast_hours": 2})
    assert res_ok.status_code == 200
    assert res_ok.json()["status"] == "SUCCESS"


def test_simulation_step_and_validation(client):
    res_reset = client.post("/api/simulation/reset")
    assert res_reset.status_code == 200
    assert res_reset.json()["status"] == "RESET_SUCCESS"

    res_step = client.post("/api/simulation/step", json={"minutes_delta": 15.0})
    assert res_step.status_code == 200
    data = res_step.json()
    assert "telemetry" in data
    assert "control_log" in data
    assert "savings" in data

    # Invalid negative timestep rejected by Pydantic v2
    res_bad = client.post("/api/simulation/step", json={"minutes_delta": -10.0})
    assert res_bad.status_code == 422
    assert res_bad.json()["error"]["code"] == "VALIDATION_ERROR"


def test_run_id_path_traversal_blocked(client):
    bad_ids = ["..", "..%2Fetc%2Fpasswd", "bad;id", "run$123", "../secret"]
    for bad_id in bad_ids:
        res_get = client.get(f"/api/database/run/{bad_id}")
        assert res_get.status_code in (400, 404)

        res_export = client.post(f"/api/database/export/{bad_id}")
        assert res_export.status_code in (400, 404)


def test_sanitized_500_response(client, monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("INTERNAL_SECRET_PASSWORD_123")

    monkeypatch.setattr(dashboard_app_module.mcp_server, "read_power", boom)
    res = client.get("/api/energy")
    assert res.status_code == 500
    body = res.json()
    assert "error" in body
    assert body["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert "INTERNAL_SECRET_PASSWORD_123" not in res.text
    assert "Traceback" not in res.text


def test_rate_limiter_returns_429_with_retry_after(client):
    dashboard_app_module.app.state.rate_limiter = dashboard_app_module.SlidingWindowRateLimiter(
        max_requests=3,
        window_seconds=30,
    )
    for _ in range(3):
        ok_res = client.get("/api/mcp/tools")
        assert ok_res.status_code == 200

    limited_res = client.get("/api/mcp/tools")
    assert limited_res.status_code == 429
    assert "Retry-After" in limited_res.headers
    assert int(limited_res.headers["Retry-After"]) >= 1
    assert limited_res.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"


def test_websocket_telemetry(client):
    with client.websocket_connect("/ws/telemetry") as ws:
        initial = ws.receive_json()
        assert initial["type"] == "snapshot"
        assert initial["tools_count"] == 13

        ws.send_json({"action": "ping"})
        pong = ws.receive_json()
        assert pong["type"] == "pong"

        ws.send_json({"action": "step", "minutes_delta": 15.0})
        step_msg = ws.receive_json()
        assert step_msg["type"] == "telemetry"
        assert "telemetry" in step_msg
        assert "control_log" in step_msg
        assert "savings" in step_msg
