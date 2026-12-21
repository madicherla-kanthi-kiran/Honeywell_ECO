# Benchmarks

Measured locally on 2026-12-21 (Python 3.12, single machine, synthetic/local workloads). These are reproducibility checks, not production capacity claims; rerun the command on your hardware before quoting a number.

No standalone benchmark script yet. Measured smoke timing on 2026-12-21: `47 passed in 1.17s` (`python -m pytest tests -q`). The simulation figures quoted in docs/ARCHITECTURE.md (19.0% kWh reduction vs baseline, 100% ASHRAE 55 comfort compliance) come from the closed-loop simulation, not from a throughput benchmark; rerun `python run_demo.py` to reproduce them before quoting.
