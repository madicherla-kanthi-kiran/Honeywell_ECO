# Failure Modes

Known limits, stated plainly. Each entry says what breaks, why, and what to do instead.

## Simulation vs building

- **EnergyPlus model is not a calibrated twin.** The 19.0% kWh saving and ASHRAE 55 compliance in docs/ARCHITECTURE.md are simulation results against the baseline IDF; a real building needs sensor calibration before setpoints are trusted.
- **Comfort model is PMV-based.** Occupant clothing/activity assumptions move the comfort band; the [-0.5, +0.5] PMV window is only as good as those inputs.
- **Actuation writes IDF setpoints.** A bad optimisation cycle persists into the model file; keep the baseline IDF under version control and diff before applying.

## Runtime

- **SQLite history is single-writer.** The closed loop, dashboard and telemetry stream share one database file; concurrent writers serialise.
- **MCP tool surface is allowlisted (13 tools).** New tools must be added explicitly; do not widen the allowlist to make a demo pass.
