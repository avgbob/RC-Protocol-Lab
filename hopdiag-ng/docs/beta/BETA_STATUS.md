# HOPDIAG-NG Collections 0.1.0-beta: status against the acceptance criteria (2026-12-19)

**Summary:** the application, collections, simulation and historical replay are working and tested. The IRX4 capture
path is implemented, compiled and simulated, and **not hardware-validated**: no firmware was flashed and nothing was
run on a module. By the acceptance rule this is a **reviewable beta candidate, not yet a working beta**: criterion 3
and the hardware half of criterion 4 wait for the operator checklist.

Levels: **sim** simulation-verified · **hist** historical-capture-verified · **build** build-verified ·
**hw** hardware-verified (none yet).

| # | Criterion | Status | Level | Evidence |
|---|---|---|---|---|
| 1 | Clean checkout installs and launches on Windows with documented steps | partly | build/sim on Linux | clean clone and unpacked zip pass `--self-test` and the browser test on Linux, Python 3.13. Not run on Windows |
| 2 | Collection, simulation, complete workflow without hardware | met | sim | `test_app_gui.py` (17 checks in headless Chrome), `test_collections.py` |
| 3 | Module: receive-only capture path, immutable storage, resume/stop, offline report | implemented, not validated | sim + build | `test_irx4_firmware_sim.py`, `test_collections.py`; operator procedure in `HARDWARE_VALIDATION_CHECKLIST.md` |
| 4 | Honest status for all four chips | met as a statement; none hw | sim + build | `CAPABILITIES_AND_LIMITS.md` §2 |
| 5 | Historical and synthetic fixtures still pass; new tests | met | hist + sim | 19 of 19 runnable earlier tests pass; replay still 12 reproduced, 2 partial; 5 earlier F35-engine tests need production-driver host binaries and were not run (also not run before this work) |
| 6 | Planner on held-out examples, with reasons, no tuning | evaluated once | sim | `results/irx4_beta_20261219/heldout_first_run.json`; see below |
| 7 | Known-protocol comparison cannot contaminate the blind record | met | sim | comparison reads a frozen, hashed result and writes one separate file; `test_collections.py` |
| 8 | Clean-checkout reproduction, checksums, privacy audit, walkthrough | met except Windows run | build | `results/irx4_beta_20261219/` |
| 9 | Package, user guide, capability report, hardware checklist, verification marks | met | - | `docs/beta/`, package zip |

## Held-out evaluation (first and only run, parameters fixed beforehand)

| World | Inside the blind envelope | Correct | Missed or open |
|---|---|---|---|
| H1 250k, 4 hops, PN9 | yes | rate, check, 4 of 4 channels, both control bytes | - |
| H2 125k, 8 hops, CCITT | yes | rate, check, both control bytes | 5 of 8 hop channels found |
| H3 500k, single channel | yes | rate, check, channel, throttle byte | steering byte not attributed (scored as a miss) |
| H4 different bind and link sync | yes | rate, check on bind frames, energy on true channels | link frames not decoded; control bytes open |
| H5 1 Mbit/s | no | energy on a true channel; abstained on rate and content; instrument limit stated | - |
| H6 undemodulable bursts | no | abstained on rate and content; instrument limit stated | no energy candidate reported on the true channels |

No wrong rate, check or channel was asserted in any world. Every planner decision carried a reason. Nothing in the
engine was changed after this run.

## Engine defects found and fixed during this work (before the held-out run)

1. **CRC acceptance:** a wrong check was accepted on 3 of 30 frames of a simulated link with a counter (CRC
   linearity makes such hits dependent). A check must now also close on at least half of the distinct frames.
2. **Uncoded frames:** control bytes at the end of an uncoded frame were excluded from field attribution.
3. **Second frame type** of one framing with another length was not decoded; now searched over the length only.
4. **Report** crashed on uncoded framings.
5. The engine now retries at the longest capture the instrument offers instead of giving up the step.

## Known issues

- One collection test once reported differing findings between a live simulated run and its re-analysis while the
  machine was heavily loaded; it did not recur in later runs. Suspected: timing of an operator action against a
  running capture in the simulated transport. The test prints the difference if it happens again.
- Statements in findings are the engine's raw wording (channel lists, Python-style values).
- Timestamps and the CC2500 carrier-sense threshold are unknown on hardware.
- The Windows launcher and COM-port handling were written for Windows but not run there.
- A7105 capture exists in the firmware but the engine does not use it; CYRF6936 is energy survey only.
