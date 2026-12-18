# HOPDIAG Deterministic Mathematical Discovery & Adaptive Experiment Planning

Pure Python 3 standard-library prototype (`hopdiag_discovery/`) for zero-LLM, deterministic RC protocol discovery and adaptive experiment selection.

## Quickstart (Zero External Dependencies)

```bash
cd research/HOPDIAG_DETERMINISTIC_DISCOVERY

# 1. Run full unit-test suite
python3 -m unittest discover -s tests -v

# 2. Rebuild fixtures, run unbiased F35 replay, run 28-run benchmark, and run frequency reconciliation
python3 -m hopdiag_discovery.cli run-all

# 3. Inspect individual commands
python3 -m hopdiag_discovery.cli replay-f35
python3 -m hopdiag_discovery.cli benchmark
python3 -m hopdiag_discovery.cli reconcile-freq
```

## Directory Structure

- `hopdiag_discovery/`: 16-module pure-Python discovery, guided-capture, and experiment-planning package.
- `tests/`: Deterministic unit tests covering all 21 discovery modules, guided-capture detectors, safety filters, and adversarial planner cases.
- `fixtures/historical/` & `fixtures/synthetic/`: Reproducible JSON test fixtures.
- `benchmarks/`: Machine-generated JSON/CSV outputs (`f35_replay_results.json`, `benchmark_results.csv`, `benchmark_results.json`, `freq_reconciliation.json`).
- Specification & report documents:
  - `DETERMINISTIC_DISCOVERY_ARCHITECTURE.md`
  - `HYPOTHESIS_GENERATOR_SPEC.md`
  - `GUIDED_CAPTURE_ANALYSIS.md`
  - `EXPERIMENT_SELECTION_ALGORITHM.md`
  - `OBSERVABILITY_AND_CAPABILITY_MATRIX.csv`
  - `F35_DISCOVERY_REPLAY.md`
  - `ADAPTIVE_VS_FIXED_CAPTURE_BENCHMARK.md`
  - `STATISTICAL_VALIDATION_SPEC.md`
  - `HOST_ENGINE_INTERFACE_CONTRACT.md`
  - `FREQUENCY_TABLE_RECONCILIATION.md`
  - `COUNTEREXAMPLES_AND_FAILURE_CASES.md`
  - `PROVENANCE.md`, `SHA256SUMS.txt`
