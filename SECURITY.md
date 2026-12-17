# Security Policy — Honeywell ECO

- **No Raw Exception Leaks**: Dashboard JSON/WebSocket endpoints return sanitized error payloads without tracebacks.
- **MCP Tool Allowlist**: Tool execution validates inputs strictly against `StrictBaseModel` (`extra="forbid"`) and `MCP_TOOL_SCHEMAS`.
- **Path Traversal Prevention**: Simulation run IDs and IDF file lookups pass `_validate_run_id` and `_resolve_safe_path` boundary checks.
- **Abuse & Header Controls**: Sliding-window HTTP `429` rate limiting, explicit `ALLOWED_ORIGINS` CORS, strict CSP, and non-root Docker execution.
