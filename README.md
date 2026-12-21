# 🌿 Eco-Loop Building Agents — SmartBuildingAI v2.0

[![CI](https://github.com/madicherla-kanthi-kiran/Honeywell_ECO/actions/workflows/ci.yml/badge.svg)](https://github.com/madicherla-kanthi-kiran/Honeywell_ECO/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **Autonomous Physical AI Closed-Loop Building Energy Optimization Platform**  
> EnergyPlus Physics Engine · Model Context Protocol (MCP) · Open-Source LLM · SQLite Telemetry Database

---

## 🏆 Verified Performance (Physics Emulator Mode)

| Metric | Result |
|--------|--------|
| ⚡ Energy Savings | **19.0%** kWh reduction vs baseline |
| 🌫️ Carbon Reduction | **23.4%** CO₂ emissions reduction |
| 😊 PMV Comfort Compliance | **100%** within ASHRAE 55 [-0.5, +0.5] |
| 🔧 MCP Tools | **13** JSON-RPC endpoints |
| 🧪 Test Suite | **47/47 passing** |

---

## 🏗️ Architecture

```mermaid
flowchart LR
    Physics[EnergyPlus / physics emulator] --> Sensors[Sensor collector] --> DB[(SQLite telemetry)]
    DB --> Agent[Cognitive agent: local LLM + reasoning + domain rules]
    Agent --> MCP[MCP server, 13 tools] --> Actuator[HVAC actuator] --> Injector[IDF injector] --> Physics
    Agent --> Evaluator[Evaluator / self-correction]
    DB --> Dashboard[FastAPI dashboard]
```

```
EnergyPlus Physics Engine ──→ Sensor Collector ──→ SQLite DB
        ↑                                              │
        │                                              ▼
   IDF Injector ←── HVAC Actuator ←── MCP Server (13 tools)
                                              │
                                              ▼
                                    Cognitive Agent
                               ┌────────────┼────────────┐
                               │            │            │
                          LLM Client   Reasoning    Domain Rules
                         (Ollama/      Chains       (Fallback)
                          LM Studio)   (4 chains)
                               │            │            │
                               └────────────┴────────────┘
                                              │
                                    Evaluator (Self-correction)
                                              │
                                    FastAPI Dashboard (Port 8000)
```

---

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the Full Demo

```bash
python run_demo.py
```

This will:
- Execute a 24-hour closed-loop simulation (96 × 15-min timesteps)
- Print a live telemetry table with control decisions
- Persist all data to `database/smartbuilding.db`
- Export results to `energyplus/ai_results.csv`
- Launch the web dashboard at `http://localhost:8000`

### 3. Docker (Optional)

```bash
docker compose up
```

---

## 📁 Project Structure

```
llmhoneywell/
├── config.yaml                    # Central configuration
├── run_demo.py                    # Single-command demo launcher
├── Dockerfile / docker-compose.yml
├── requirements.txt
│
├── models/
│   ├── baseline_building.idf      # EnergyPlus building model (baseline)
│   └── ai_optimized_building.idf  # AI-injected setpoints (generated)
│
├── src/
│   ├── engine/
│   │   ├── physics_simulator.py   # BuildingPhysicsEngine — thermal DE solver
│   │   ├── idf_parser.py          # IDFParser — regex AST IDF manipulation
│   │   └── energyplus_wrapper.py  # Native EnergyPlus binary bridge
│   ├── mcp_server/
│   │   └── building_mcp.py        # BuildingMCPServer — 13 MCP tools
│   ├── agent/
│   │   ├── cognitive_engine.py    # CognitiveAgent — LLM + Rules orchestrator
│   │   └── control_rules.py       # DomainPhysicsRules — ASHRAE physics rules
│   └── dashboard/
│       ├── app.py                 # FastAPI server (15 endpoints)
│       └── templates/index.html   # Interactive dashboard (7 charts)
│
├── api/                           # API layer
│   ├── sensor_reader.py           # SensorDataCollector
│   ├── actuator.py                # HVACActuator (safety validation)
│   ├── energyplus_api.py          # Unified EnergyPlus interface
│   ├── runtime_controller.py      # Closed-loop pipeline orchestrator
│   └── simulation_runner.py       # High-level runner
│
├── llm/                           # LLM integration
│   ├── local_llm.py               # Unified LLM client (Ollama/LM Studio)
│   ├── prompt.py                  # System prompt + telemetry formatter
│   ├── reasoning.py               # 4 reasoning chains
│   ├── planner.py                 # Multi-step lookahead planner
│   └── evaluator.py               # Post-action effectiveness evaluator
│
├── mcp_server/                    # Additional MCP tools
│   ├── weather_tool.py            # read_weather
│   ├── energy_tool.py             # read_power
│   ├── modify_idf_tool.py         # modify_setpoint
│   ├── log_parser.py              # parse_logs
│   └── validation_tool.py         # validate_action
│
├── optimisation/                  # Optimization modules
│   ├── hvac_optimizer.py          # Multi-objective optimizer
│   ├── comfort_model.py           # ASHRAE 55 PMV/PPD model
│   ├── occupancy_predictor.py     # Occupancy forecasting
│   ├── weather_predictor.py       # Weather forecasting
│   └── carbon_optimizer.py        # Carbon-aware scheduling
│
├── database/
│   ├── schema.sql                 # SQLite schema
│   └── history.py                 # SimulationDB — CRUD + export
│
├── data/                          # Reference data profiles
│   ├── occupancy.csv
│   ├── weather.csv
│   ├── electricity_price.csv
│   ├── carbon_intensity.csv
│   └── sensors.csv
│
├── dashboard/                     # Dashboard utilities
│   ├── charts.py                  # Chart data formatters
│   └── comparison.py              # Baseline vs AI comparison
│
├── logs/                          # Auto-generated runtime logs
└── tests/                         # Test suite (47 tests)
    ├── test_physics_engine.py
    ├── test_idf_parser.py
    ├── test_mcp_server.py
    ├── test_closed_loop.py
    ├── test_database.py
    ├── test_optimisation.py
    └── test_validation.py
```

---

## 🔧 MCP Tools (13 Endpoints)

| Tool | Description |
|------|-------------|
| `parse_idf_file` | Parse EnergyPlus IDF building model |
| `stream_simulation_step` | Advance simulation 15 min, return telemetry |
| `apply_ecm_controls` | Inject HVAC setpoints into IDF |
| `extract_simulation_logs` | Parse EnergyPlus `.err` logs |
| `evaluate_savings_metrics` | Compute energy/carbon/PMV savings |
| `read_weather` | Current + forecast weather conditions |
| `read_power` | Instantaneous + cumulative energy metrics |
| `modify_setpoint` | IDF setpoint injection with safety bounds |
| `parse_logs` | Log analysis with severity classification |
| `validate_action` | Pre-injection safety validation |
| `read_temperature` | Zone and outdoor temperature snapshot |
| `restart_simulation` | Reset simulation to hour 0 |
| `save_results` | Export results to CSV |

---

## 🤖 LLM Configuration

The agent supports any local LLM via `config.yaml`:

```yaml
llm:
  provider: "ollama"                 # "ollama" | "lmstudio" | "openai_compatible"
  base_url: "http://localhost:11434"
  model: "llama3:latest"
  timeout_seconds: 5.0
  fallback_to_rules: true            # Domain physics rules used when LLM unavailable
```

**Decision Priority:** LLM (if available) → Domain Physics Rules (always active)

---

## 🧪 Running Tests

```bash
# All tests
python -m pytest tests/ -v

# Specific suites
python -m pytest tests/test_closed_loop.py -v      # End-to-end closed-loop
python -m pytest tests/test_optimisation.py -v     # Optimization modules
python -m pytest tests/test_database.py -v         # Database layer
python -m pytest tests/test_validation.py -v       # MCP tools
```

---

## 🎛️ Control Strategy

The agent implements 5 core energy conservation strategies:

1. **Pre-Cooling** — Lowers cooling setpoint to 23°C during low-carbon solar peak (10:00–15:00) to store thermal energy in building mass
2. **Peak Load Shedding** — Raises setpoint to 25.5°C during high-carbon/high-price evening hours (17:00–20:00)
3. **Economizer Free-Cooling** — Opens OA damper when outdoor temp < zone temp
4. **Night Setback** — Cooling 27.5°C / Heating 17.5°C during unoccupied hours
5. **Demand Response** — Reduces HVAC load during electricity peak pricing windows

---

## 📊 Dashboard Features

The web dashboard (`http://localhost:8000`) provides:

- **KPI Cards** — Energy savings %, Carbon reduction %, Peak shaved kW, PMV compliance %
- **7 Charts** — Power demand, Temperature/setpoints, PMV comfort, Carbon intensity, CO₂/IAQ, Weather, Occupancy
- **Agent Log Stream** — Real-time MCP tool calls and reasoning chain outputs
- **MCP Tools Panel** — All 13 tool definitions with interactive display
- **CSV Export** — One-click export of full simulation telemetry
- **Tab Navigation** — Charts / Carbon & IAQ / MCP Tools views
