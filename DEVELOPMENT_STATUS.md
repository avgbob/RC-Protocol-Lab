# Unified RC Protocol Lab development status

Branch: `codex/unified-protocol-lab-gui`. Base: `a013fff`.

## Completed

- Located the existing Collections application, browser UI, evidence store, R2 recorder and analyzer.
- Recorded source-based reuse decisions in `REUSE_AUDIT.md`.
- Added a P51 R2 guided plan, fixture catalog, offline import, immutable raw-byte preservation, analysis endpoint and event timeline page at `/p51`.
- Verified a preserved RX07 fixture round-trips through Collections ZIP export/import byte-for-byte.
- Added explicit-confirmation, read-only P51 USB recording using the preserved R2 recorder. The GUI displays status and retains partial evidence on cancellation.
- Built `dist/RC-Protocol-Lab-GUI-review.zip` with Windows launcher, bundled Python dependencies, preserved R2 fixtures, README and SHA-256 manifest. Extracted package self-test passed on Linux.
- Exercised the real HTTP application in headless Chromium: created a Collection, imported a preserved R2 capture, rendered 81 events and saved `docs/screenshots/p51-replay.png`.
- Added append-only P51 operator step history with start, pause, resume, retry, skip, complete and abort. The browser test exercises transitions; Collections export retains the history.

## Current work

- Priority changed to optional computer-controlled P51 diagnostic mode. `COMPUTER_CONTROL_REUSE_AUDIT.md` records recovered HOPDIAG and R2 components. Next: establish a safe state boundary and build capability, then implement the narrow control command set and simulator.

## Tests

- `python3 hopdiag-ng/host/tests/test_p51_workflow.py`: 4 passed. `python3 -m py_compile` passed for the new adapter and app. The pre-existing Collections exporter emits `ResourceWarning` for unclosed scan handles; export still verified.
- `python3 tools/test_gui_browser.py`: passed in Linux Chromium.
- Extracted ZIP: every SHA256SUMS entry matched; `python3 hopdiag-ng/app/hdng_app.py --self-test` passed.

## Known limitations

- No hardware or Windows runtime validation in this workspace.
- Existing R2 firmware remains unchanged.
- The live P51 COM path is source-reviewed and has approval-gate tests; it has not been tested on hardware in this workspace.
- The current source checkout alone is not a standalone Windows review package.
- Windows execution has not been tested. The ZIP requires an existing Python 3 installation but no manual pip installation.
- The P51 workflow tracks step state but does not yet select conditional next experiments from evidence.
- Live USB capture has no hardware validation from this workspace.
- Computer control is research and development only at this checkpoint; no computer-control firmware or flashable artifact exists yet.

## Resume

1. Read `REUSE_AUDIT.md` and this file.
2. Inspect `hopdiag-ng/app/hdng_app.py`, `hopdiag-ng/app/ui.html`, `p51-v13/consolidated-build-r2/bench_recorder.py`, and `p51-v13/contributor-r2-run/p51_decide.py`.
3. Add explicit operator-initiated P51 recorder integration with bounded duration, status and cancellation, while preserving its read-only serial behavior.
4. Run application and package tests. Commit and push each milestone; verify remote SHA.
