# Examples

- `python run_demo.py` — 24-hour closed-loop simulation with database persistence, then the dashboard. It writes simulation history; run it in a checkout you can reset.
- `python -m pytest tests -q` — 47 tests: closed loop, dashboard API, database, IDF parser, MCP server, optimisation, physics engine and validation.
