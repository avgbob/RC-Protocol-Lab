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
- Implemented first optional P51 USB control source slice (`P51_control.h`) with HOPDIAG framing, bounded command parsing, RF-off entry, config readback, one-run authorization, bounded bind and watchdog. Built 66,584-byte development image using pinned toolchain; it has **not** passed integration or hardware validation.
- Built with `P51_CONTROL_USB` disabled and reproduced the preserved R2 binary SHA-256 `e41004b8…` byte-for-byte.
- Executed the actual C++ parser with a mocked radio: sequence replay, configuration, authorization, run, watchdog, stop and release passed.
- Added the HOPDIAG-framed host runner for the two-window aircraft-off A0 sequence. It retains exact `P` lines separately from `Z` command traffic, verifies settings by STATUS readback, sends heartbeats, and issues STOP in `finally`. Control ownership remains until an explicit RELEASE or module power cycle.
- Corrected control-command overhead accounting in `p51_service()`, rejected oversized/malformed command lines, and added host emergency cancellation with STOP. Four fake-serial tests and the executed C++ parser harness pass. The previous development image is superseded; rebuild after this source commit.
- Integrated the controlled runner as a separate GUI action with exact aircraft-off authorization and emergency-stop signalling. The original read-only recorder remains available. Five GUI API tests pass.
- Preserved the 66,696-byte control image, SHA-256 `769b51ad3050e33961a95fe9152ebd61fd82e4c7d939bc17922f4018f503a4db`, with source commit `b57e3c6`, pinned build log/map/provenance and checklist. Two builds matched; disabling control reproduced the original R2 image byte-for-byte. This is bench-only and not flash-approved.
- Recovered Claude's `2aa1463` P51 transition study verbatim and corrected its experiment definition for workload, 75% two-receiver blindness, unvalidated clock alignment, observed-vs-transmitted packets and adaptive stopping. All 11 listed concrete commands pass the unchanged receive-only allowlist.

- Recovered Claude SGF22 initialization evidence at `4e31491`, preserved its verbatim note, verified R2 preset defaults against `SGF22_nrf24l01.ino`, and documented the 11-parameter atomic control roadmap. This is design only; current control firmware does not accept those fields. Recovered F35 source-derived receiver model; it is not P51 validated.

## Current work

- GUI, serial lifecycle, simulated control and extracted-package milestones are implemented and preserved. Optional D now has two verified receive-only ports, a matching-A0 retune gate and separate immutable captures; its clock accuracy remains hardware-unvalidated. `GUI_MILESTONE_VERIFICATION.md` records limits. Historical USB firmware integration awaits Claude's audit.

- Corrected adaptive step progression: after sufficient A confirmation captures the generic executor recommends B21; after repeatable B21 evidence it offers B52 only as an explicit option. B52/B36/B68 are now marked optional in the study definition, and the GUI requires opt-in. No second receiver is silently assumed for D.

- Replaced read-only recorder process termination with a graceful stop file, preserving a partial evidence summary and tail. Added independent background session finalization, restart detection, and cross-workflow port guards. USB errors remain explicitly partial; reconnect requires a new verified session. New lifecycle tests cover cancellation, browser-free finalization, restart and port ownership. Next rebuild and retest the extracted package.

- Updated the Windows review ZIP with simulator, orchestration and live capture dependencies. Independently extracted it under `/tmp`, authenticated all 2,200 files, ran the packaged self-test and Chromium workflow (including simulated A0 export) against the extracted app on Linux. Package SHA-256 `885ffcab51ef7b1dcc0d0791f41a4ac187af6408a1501abf21d40ba9e979e3dc`. Windows runtime and IRX4 timing are not validated.

- Completed a simulated computer-controlled A0 lifecycle using the actual host runner through an injected transport: capability discovery, approval, RX/Option readback, logging-off baseline, logged bind acquisition, STOP, tail check, independent R2 analysis, adaptive recommendation and SHA-256 ZIP export. The unified Collections experiment dashboard starts and monitors this simulator. No live firmware, port or RF is used. Next strengthen API/browser lifecycle tests and package extraction.

- Added `p51-v13/control_simulator.py`, a purely simulated P51_CTRL_1 transport plus proposed atomic configuration contract. It supports capabilities, sequence replay, readback, validation, authorization, bounded runs, STOP/RELEASE, timeouts and watchdog. The actual `run_aircraft_off` host runner completed two simulated phases; no RF or serial port was used. `P51_CONTROL_HEADER_AUDIT.md` distinguishes current executable firmware commands from simulator-only proposals. Next connect the simulator to the unified GUI and lifecycle runner.

- Hardened guided capture across browser inactivity, USB loss/reconnect and interrupted-process recovery. Reconnect re-verifies receive-only identity before another run; disconnect degrades capture evidence. Raw partial tails are preserved and final session state reports them. P51 event review now paginates and filters against the full raw record set. Next add a controllable USB simulator and acceptance flow.

- Added the generic Collections experiment dashboard with instrument identity/capabilities, capture phase, requested channel, recording status, live reader counters, adaptive recommendation, prompt actions, pause/stop/reconnect controls and browser-refresh persistence. A simulated receive-only instrument completed the HTTP API flow and exported verified evidence. Hardware and Windows remain unvalidated. Next harden serial lifecycle and add computer-control simulator.

## Tests

- Latest review ZIP: 15,581,805 bytes, SHA-256 `cc495c78b264e771516395ea724c0b819c8b9c29a4fc63adfb7ccf081b3f05ad`; extracted-package self-test and Chromium simulated workflow passed with 2,202 authenticated files. Original R2 binary `e41004b8…` and bench control binary `769b51ad…` remain unchanged.

- `python3 hopdiag-ng/host/tests/test_experiment_dual.py`: passed using preserved stock A0 packet bytes, two simulated receive-only readers and retune after ten matching A0s. `test_experiment_live.py`: 6 passed. Chromium dashboard passed.

- `test_experiment_plan.py`: 5 passed after optional-step and next-step rules. `test_experiment_live.py`: 5 passed. Chromium dashboard and API smoke tests passed.

- `test_recorder_lifecycle.py`: 1 passed with a fake serial port and graceful cancellation. `test_p51_workflow.py`: 10 passed, including background finalization, port ownership and restart.

- `python3 tools/test_extracted_gui_package.py`: passed (2,200 checksums, packaged self-test, browser simulation flow).

- `python3 p51-v13/tools/test_control_experiment.py`: 3 passed, including archive hash verification, rejected authorization and emergency cancel. `python3 tools/test_gui_browser.py`: passed a simulated control experiment from the generic dashboard through archive completion.

- `python3 p51-v13/tools/test_control_simulator.py`: 4 passed, including real host runner, atomic config/readback, invalid combination, retries, watchdog and disconnect.

- `test_experiment_live.py`: 5 passed, including disconnect/reconnect, browser closure and partial tail. `test_p51_workflow.py`: 6 passed, including full event pagination/filter. `test_ng_reader.py`: passed. Chromium replay passed.

- `python3 hopdiag-ng/host/tests/test_experiment_api.py`: passed with simulated receive-only instrument, immutable capture, collection verification and export. `python3 tools/test_gui_browser.py`: passed with new dashboard in system Chromium.

- `python3 hopdiag-ng/host/tests/test_experiment_live.py`: 2 simulator tests passed (capture persistence and interrupted-run recovery). `python3 hopdiag-ng/host/tests/test_experiment_plan.py`: 4 passed. `python3 -m py_compile hopdiag-ng/app/hdng_app.py`: passed.

- Rebuilt deterministic `dist/RC-Protocol-Lab-GUI-review.zip` with live guided capture and control simulator; SHA-256 `cc495c78b264e771516395ea724c0b819c8b9c29a4fc63adfb7ccf081b3f05ad`; deterministic builds matched and all 2,202 package checksums passed after independent extraction.
- `python3 hopdiag-ng/host/tests/test_experiment_plan.py`: 4 passed. Experiment API smoke test passed. `python3 tools/test_gui_browser.py` with system Chromium: passed, including plan view and P51 replay. Existing `test_app_gui.py` expects a separate Playwright browser install and cannot launch in this runtime.

- `python3 hopdiag-ng/host/tests/test_p51_workflow.py`: 4 passed. `python3 -m py_compile` passed for the new adapter and app. The pre-existing Collections exporter emits `ResourceWarning` for unclosed scan handles; export still verified.
- `python3 tools/test_gui_browser.py`: passed in Linux Chromium.
- Extracted ZIP: every SHA256SUMS entry matched; `python3 hopdiag-ng/app/hdng_app.py --self-test` passed.

## Known limitations

- No hardware or Windows runtime validation in this workspace.
- Existing R2 firmware remains unchanged.
- The live P51 COM path is source-reviewed and has approval-gate tests; it has not been tested on hardware in this workspace.
- The Windows review ZIP contains runtime Python modules and fixtures; its actual Windows execution remains untested.
- Windows execution has not been tested. The ZIP requires an existing Python 3 installation but no manual pip installation.
- The generic guided workflow recommends B21 after sufficient A evidence and offers optional channels explicitly. D supports two verified receive-only receivers and an A0-based affine clock fit; physical synchronization accuracy is not validated.
- Live USB capture has no hardware validation from this workspace.
- Computer control remains research and development only; no flash approval or hardware validation exists.
- The preserved `computer-control-bench` image includes the readback correction, but no control image is flash-approved; scheduler/RF transition review remains.
- The preserved computer-control image is pinned in `p51-v13/computer-control-bench/`; Claude is independently auditing historical USB firmware. Do not treat this image as flash-approved.
- The ZIP includes the unchanged bench binary and runner, plus the simulated control workflow. Claude is independently auditing historical USB firmware; no image is flash-approved.
- `python3 p51-v13/tools/test_computer_control_runner.py`: 4 passed with fake serial; `g++ ... test_p51_control.cpp`: passed.

## Resume

1. Read `GUI_MILESTONE_VERIFICATION.md`, `P51_CONTROL_HEADER_AUDIT.md`, and this file.
2. Run `python3 tools/test_extracted_gui_package.py` and the focused test commands listed above. Do not call simulator evidence hardware evidence.
3. (Research only, off the critical path: `SINGLE_INSTRUMENT_ARCHITECTURE.md` §4.) Validate optional D on actual receive-only devices only after measuring clock alignment and confirming retune timing; the simulation uses preserved stock packet bytes and does not establish physical accuracy.
4. Await Claude's USB regression findings before adding the simulator-only atomic configuration commands to firmware. Preserve both existing binary hashes.
5. Commit and push each further milestone, verify remote SHA; make a recovery bundle immediately if pushing fails.
