# Unified RC Protocol Lab development status

Branch: `codex/unified-protocol-lab-gui`. Base: `a013fff`.

## Completed

- Located the existing Collections application, browser UI, evidence store, R2 recorder and analyzer.
- Recorded source-based reuse decisions in `REUSE_AUDIT.md`.
- Added a P51 R2 guided plan, fixture catalog, offline import, immutable raw-byte preservation, analysis endpoint and event timeline page at `/p51`.
- Verified a preserved RX07 fixture round-trips through Collections ZIP export/import byte-for-byte.
- Added explicit-confirmation, read-only P51 USB recording using the preserved R2 recorder. The GUI displays status and retains partial evidence on cancellation.

## Current work

- Add a standalone Windows review package and browser-level verification.

## Tests

- `python3 hopdiag-ng/host/tests/test_p51_workflow.py`: 3 passed. `python3 -m py_compile` passed for the new adapter and app. The pre-existing Collections exporter emits `ResourceWarning` for unclosed scan handles; export still verified.

## Known limitations

- No hardware or Windows runtime validation in this workspace.
- Existing R2 firmware remains unchanged.
- The live P51 COM path is source-reviewed and has approval-gate tests; it has not been tested on hardware in this workspace.
- The current source checkout alone is not a standalone Windows review package.

## Resume

1. Read `REUSE_AUDIT.md` and this file.
2. Inspect `hopdiag-ng/app/hdng_app.py`, `hopdiag-ng/app/ui.html`, `p51-v13/consolidated-build-r2/bench_recorder.py`, and `p51-v13/contributor-r2-run/p51_decide.py`.
3. Add explicit operator-initiated P51 recorder integration with bounded duration, status and cancellation, while preserving its read-only serial behavior.
4. Run application and package tests. Commit and push each milestone; verify remote SHA.
