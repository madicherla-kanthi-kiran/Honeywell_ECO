# ADR-001: Strict Schema Allowlists & Comfort-Bounded MCP Closed Loop

- **Status**: Accepted
- **Context**: LLM/cognitive planners proposing arbitrary HVAC schedules can violate occupant comfort bounds or pass unsafe arguments to simulation file paths.
- **Decision**: Route all tool calls through Pydantic v2 `StrictBaseModel` (`extra="forbid"`), enforce run-ID path sanitization (`_resolve_safe_path`), and gate setpoint actuation behind ASHRAE 55 comfort validation.
- **Consequences**: Prevents path traversal and unsafe thermal extremes while retaining full `19%` energy savings.
