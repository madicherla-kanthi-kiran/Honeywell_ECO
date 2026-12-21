# Roadmap

Eco-Loop building agents: EnergyPlus HVAC simulation with an MCP
interface, comfort verification and telemetry. Python, FastAPI, 47 tests.

## Now
- Reproducible simulation runs: fixed seed/config recorded with every
  result so the energy-saving number can be re-derived.
- Comfort-constraint violation report alongside energy saved, so savings
  are never reported without the comfort cost.

## Next
- Sensitivity sweep over setpoint ranges and occupancy schedules.
- Telemetry dashboard export for offline analysis.

## Later
- Comparison against a rule-based baseline controller on the same
  building model.

## Not planned
- Reporting savings from a single unseeded run.
