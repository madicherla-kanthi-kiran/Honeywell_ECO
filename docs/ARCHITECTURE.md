# Architecture — Honeywell ECO (Closed-Loop Building Agents)

```mermaid
flowchart LR
    EP[EnergyPlus Physics Engine] -->|Thermal Telemetry| SC[Sensor Collector]
    SC --> DB[(SQLite History DB)]
    DB --> MCP[MCP Tool Server - 13 Allowlisted Tools]
    MCP --> AG[Cognitive Optimizer + ASHRAE 55 Evaluator]
    AG -->|Comfort-Verified Setpoints| ACT[HVAC Actuator -> IDF Injector]
    ACT --> EP
    DB --> API[FastAPI Dashboard + WS Telemetry]
```

## Key Verified Metrics
- **Energy Savings**: `19.0%` kWh reduction vs baseline simulation
- **Comfort Compliance**: `100%` within ASHRAE 55 (`[-0.5, +0.5]` PMV)
- **Automated Verification**: `47 / 47` pytest tests passing
