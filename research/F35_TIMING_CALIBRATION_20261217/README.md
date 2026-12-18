# F35 TX-completion and receive-window timing calibration (14 and 17 December 2026)

This is a complete, self-contained record of the timing calibration for the SGF22 F35 sub-protocol on the IRX4 Plus. It contains:
- the report;
- every raw bench log;
- per-run tables with every exclusion and its reason;
- the analysis scripts;
- the exact firmware binaries with their ELF files;
- the source patches.

**Result:** the V13 constants W520, P95, D600 and R700 are retained.

**Firmware warning:** the calibration builds are bench diagnostics, to be used only with motors physically disconnected. They can command a small throttle step after an explicit operator confirmation. **They are not flight firmware.**

## Read first

1. `REPORT.md`: the technical report. Every statement is labelled Measured, Derived or Untested.
2. `analysis/output/summary.txt`: every measured number, as recomputed from the raw data.
3. `analysis/output/send_path_model.txt`: the compiled-code comparison of production V13, the Dec 14 calibration binary and the current calibration build.

## Layout

| Path | Content |
|---|---|
| `data/dec14_f35cal3/` | 14 Dec bridge experiments with the f35cal 3 console: E01–E15 (current driver), L01–L03 (legacy driver, kept for the record), S01–S02 (safety tests) and the three manual runs. Each has `request.json`, `result.json` or `error.json`, and `serial_raw.log`. The C-series sync and bind experiments of that day are not calibration and are not included |
| `data/dec17_f35cal4/` | 17 Dec bridge folder: all eight raw serial logs, `results/<request>/` (`request.json`, `runs.jsonl`, raw per-slot `stream_*.txt`, `summary.json`), and the `done/` and `failed/` request queues |
| `docs_dec14/` | The 14 Dec findings and the timer-wrap investigation, unchanged |
| `plans_dec17/` | Every request file prepared on 17 Dec (plan … plan_r6), including those never run |
| `firmware/` | `f35cal4/` r2, r3 and r6 (`.bin` and `.elf`); `dec14_f35cal3/` (the Dec 14 binary and its ELF); `production_reference/` (V13 and V11 AETR `.bin` and `.elf`, plus build provenance). Only the analysis uses the production files |
| `source/` | `f35cal4_commits.bundle` and `f35cal4_patches_on_V13/` (11 commits on fork commit `0030585a`; the bundle keeps the commit IDs); `f35cal3_dec14_tree_on_V11_53c42b2f.diff` (the Dec 14 tree as a diff on public V11) and `f35cal3_dec14_patches/` (the 3 original commits ending at `36d77b8`); `readable/` (the SGF22 file of each build, the r6 console header, the main-loop diff) |
| `analysis/` | `build_tables.py`, `calibration_summary.py` and `send_path_model.py`; `tools/` (bridge, console client, analyzer, PC harness, build script, Cortex-M3 send-path emulator); `output/` (the committed outputs) |
| `SHA256SUMS.txt` | SHA-256 of every file in this package except itself |

## Reproduce

```
pip install unicorn pyelftools cxxfilt
cd analysis && python3 build_tables.py && python3 calibration_summary.py && python3 send_path_model.py
```

Then compare the results with `analysis/output/`.

## Public-release changes to the raw data

- **Redacted tracebacks:** three Python tracebacks in `data/dec17_f35cal4/results/{00-P0-bind-own_194914, D3-c-standby-only, smoke-after-standby}/summary.json` contained the bench PC's user folder path. The path prefix was replaced by `<BENCH>`. Nothing else was changed.
- **Excluded request queue:** the 17 Dec `requests/` queue folder held no unprocessed files and is not included.

## Relation to other work in this repository

- `research/F35_SGF22_FINAL_20261217/`: the receiver hop-row and recovery findings. That package's analysis host tools include the Dec 14 calibration client (`f35cal_core.py`).
- `hopdiag/`: the HOPDIAG diagnostic. Its bind and initialisation procedure was ported into the 17 Dec bridge.
