# Regression preservation plan

## 1. Baseline (run on 2026-12-21 at takeover `d1b3e9a`, clean detached worktree, Linux, headless Chrome)

| Suite | Result | Guards |
|---|---|---|
| `node --test hopdiag-ng/app/ux/tests/test_guidance_units.js` | pass | transmitter profiles, stick modes 1–4, channel order never picks a stick, `upl-instr/1` parsing, engine-prompt fixture |
| `python3 tools/ux/test_ux_workflows.py` | **53 checks, 0 failed** | the UX branch's workflow guarantees: header claim, focus mode, re-arm guard, Practice makes no API calls, requested-not-measured captions, stop placement |
| `python3 hopdiag-ng/host/tests/test_app_gui.py` | FAILURES: 0 | server endpoints, refusals, "RECEIVE-ONLY" header, shutdown leaves no listener |
| `python3 hopdiag-ng/host/tests/test_p51ctl_link.py` | OK | protocol-1 host: framing, checksums, retransmission, replay handling, firmware identity refusal |
| `python3 hopdiag-ng/host/tests/test_p51ctl_experiment.py` | OK | aircraft-off experiment sequence, outcomes completed/revoked/unconfirmed/cancelled/error |
| `python3 hopdiag-ng/host/tests/test_control_state.py` | OK | **BR-3** requested/acknowledged/confirmed/refused/unknown |
| `python3 hopdiag-ng/host/tests/test_p51_workflow.py` | OK | P51 steps, state machine, catalog |
| `python3 tools/test_gui_browser.py` | pass | end-to-end browser: simulated control shows "Apply state: confirmed", P51 replay |
| `python3 hopdiag-ng/host/tests/test_hopdiag_log_browser.py` | PASSED | log analysis authorization sentence refused when missing |
| `python3 hopdiag-ng/hosted/tests/test_hosted_browser.py` | PASSED | hosted mode, saved capture recovery |
| `tools/build_gui_review.py` + `tools/test_extracted_gui_package.py` (BR-7) | 2318 authenticated files; replay passed | distributable package |

Logs: `regression_baseline_d1b3e9a.txt`. Firmware-side gates (`hopdiag-usb-audit/run_all.sh`, `test_usbctl3_matrix.py`, `test_restart_invariant.py`) belong to the acceptance workstreams and are not run or touched here.

**Rule:** every migration step (IMPLEMENTATION_ROADMAP M0–M6) must keep every row above green on its committed head, and the screenshot diff must be reviewed.

## 2. Guarantees that become explicit tests in the new shell

| ID | Guarantee | Test to add or extend |
|---|---|---|
| T-1 | STOP CONTROL is present on every route in every mode (Learn/Workbench/Research), never inside `<details>` or a collapsed panel, and is enabled whenever control is armed or a run is active | extend `test_ux_workflows.py`: walk all routes × modes; assert visibility and no `details` ancestor |
| T-2 | The arm dialog uses the exact `CONFIRMATIONS` texts, starts unticked, has no lease default, does not remember; Escape and Cancel authorize nothing; the server refuses a missing key | browser test + existing server refusal tests |
| T-3 | Requested ≠ confirmed: an `APPLIED` reply alone renders "acknowledged"; "confirmed" only after STATUS `act`=`eff`=requested, `rst=0`; a `;rep=1` reply never changes displayed configuration | unit test on the state function against `p51ctl_link.control_state` fixtures |
| T-4 | Identity verification compares the `IDENT` record with the firmware derivation; a mismatch blocks the run | unit test: derivation vs `syn_rx01_*` fixture (`589843,241,355738692`) and all 10 rows vs a compiled-image `IDENT` when available |
| T-5 | A candidate no preset realises is never applied or rounded to a preset | unit test on `validate()`/`matchPreset()` |
| T-6 | BR-7: the extracted package contains every `hopdiag-ng/app/ux/*` and Concept D asset by name | extend `tools/test_extracted_gui_package.py` |
| T-7 | Missing optional instruments produce no error, warning or readiness failure | browser test with zero optional instruments |
| T-8 | UX-23 stays: the superseded control button is disabled after every poll | already in workflow tests; keep when the P51 page moves |
| T-9 | Alignment results never render as "valid/verified" or authorise an action while the engine is unaccepted | keep `test_alignment_gui.py` on its branch; core suite asserts no automatic action anywhere |
| T-10 | Logger-only firmware (R2) never shows control actions as available | browser test with R2 identity |
| T-11 | Theme switch persists per user; dark default; reduced motion honoured | extend workflow test |

## 3. Prototype checks (this branch)

- `concept-d/shoot.py OUT`: 34 screenshots across states, themes and viewports; fails on any JavaScript error or console error.
- Derivation and hash cross-checks are recorded in RUNTIME_CAPABILITY_MAPPING §4.
