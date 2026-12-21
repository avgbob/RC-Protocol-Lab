# DEVELOPMENT_STATUS: HOPDIAG USB-control regression audit

Branch `claude/hopdiag-usb-regression-audit`, based on 4e31491.

## Constraints
- No hardware flashed, no RF transmitted.
- R2 unchanged.
- No merge into the GUI, main or upstream branches.

## Done
| Phase | State | Where |
|---|---|---|
| A provenance | done; 341_USB rebuild byte-identical | audit §1; PROVENANCE_MANIFEST.json |
| B build | done | audit §3; tests/test_binary_inspection.py |
| C scheduler | done (audit only, no fix). Race compiled into all 14 images; probable hardware occurrence in 3.3 (4 events in 110 min) | audit §4 |
| D transport | done. T-1 to T-8; 11 EXE tests on the real 3.4.1 core | audit §5 |
| E radio state | done. R-1 to R-5 | audit §6 |
| F/G/H design | done as design plus executable reference model (14 tests, vectors) | INTEGRATION_DESIGN.md |
| I differential | A vs B done; C1, C2, D, E **not executed** (need a control build and hardware) | audit §7; checklist |
| J receivers | sources preserved as verified bundles; Phase 7 statement narrowed | receiver-sources/ |

## Not done or open
- No R2 control build exists. Next step: implement `P51_USB_CONTROL` against `tests/vectors.json`, then check differential cases C1 (byte-identical when off) and C2 (RF-path function diff).
- Confirm the exact re-init call sequence in `Multiprotocol.ino` (design §1, open point).
- Scheduler fix S-1: separate commit and experimental build, not started.
- Hardware validation: none.

## Reproduce

    GCC_BIN=<xpack bin> sh hopdiag-usb-audit/run_all.sh

This runs 36 tests (Linux). Windows has not been tested.
