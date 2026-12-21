# Consolidated P51 bench-only image (UNVALIDATED)

One image covering the authorised corrections on top of Codex `d6c4fbf`: capture integrity and USB session handling, timing and integrity instrumentation, passive A1 completion, listening-preset radio state, and the conditional RX09 contrast.

| File | Content |
|---|---|
| `P51_BENCH_CONSOLIDATED_UNVALIDATED_AETR.bin` | firmware image; hash, size and signature in `EXPECTED_SHA256.txt` and `BENCH_PROVENANCE.json` |
| `build.log`, `BENCH_PROVENANCE.json` | exact build commands, compiler, board package, object and source hashes |
| `bench_recorder.py` | compatible read-only recorder (checks the image hash) |
| `analyze_capture.py` | capture summary and U-1 drain-rate measurement |
| `OPERATOR_VALIDATION_CONSOLIDATED.md` | Stage A–D procedure, acceptance criteria and P51 decision tree |
| `P51_CONSOLIDATED_DESIGN.md` | record stream, loss attribution, instrumentation, radio-state analysis, throughput threshold |
| `C1_C12_DISPOSITION.md` | independent findings against `d6c4fbf` |
| `logs/` | regression runs: commands, exit codes, counts |

Earlier images (`contributor-kit/firmware`, `bench-only-build`, `option-gate-build`) are unchanged.
