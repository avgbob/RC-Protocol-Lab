# Unified RC Protocol Lab development status

Branch: `codex/unified-protocol-lab-gui`. Base: `a013fff`.

## Completed

- Located the existing Collections application, browser UI, evidence store, R2 recorder and analyzer.
- Recorded source-based reuse decisions in `REUSE_AUDIT.md`.

## Current work

- Integrate P51 R2 guided read-only recording and replay into the Collections application.

## Tests

- No implementation tests run yet at this inventory checkpoint.

## Known limitations

- No hardware or Windows runtime validation in this workspace.
- Existing R2 firmware remains unchanged.

## Resume

1. Read `REUSE_AUDIT.md` and this file.
2. Inspect `hopdiag-ng/app/hdng_app.py`, `hopdiag-ng/app/ui.html`, `p51-v13/consolidated-build-r2/bench_recorder.py`, and `p51-v13/contributor-r2-run/p51_decide.py`.
3. Continue with a read-only P51 adapter and executable replay tests. Commit and push each milestone; verify remote SHA.
