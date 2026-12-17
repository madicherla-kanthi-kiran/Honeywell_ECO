# Changelog

## [2.1.0] — Production Hardening & WebSocket Telemetry
- Hardened FastAPI dashboard (`StrictBaseModel` MCP allowlists, path-traversal guard, sanitized 500 handler, CSP headers, `429` rate limiter).
- Added real-time `WS /ws/telemetry` streaming, externalized static assets, non-root `Dockerfile`, `pytest.ini`, and 10 FastAPI `TestClient` tests (47/47 total).
- Removed tracked `__pycache__` and `.db` artifacts from git index.
