# CURRENT_HANDOFF: Unified RC Protocol Lab takeover

**Branch:** `claude/unified-protocol-lab-takeover` (`avgbob/RC-Protocol-Lab`). The latest verified remote commit is in the push log of the most recent commit that touched this file; check it with `git ls-remote origin refs/heads/claude/unified-protocol-lab-takeover`.

**Objective:** continue Codex's full assignment (master takeover brief, 2026-12-21) offline, under the safety limits in §16. Nothing here has hardware validation.

## State

- **Milestone A (recovery):** done. See `takeover/TAKEOVER_AUDIT.md` (anchors, missing items, defects D1–D6, design decision §7, critical path §8) and `takeover/REQUIREMENTS_TRACEABILITY.md`.
- **Milestone B (baseline):** done on Linux. Results are below; logs are in `takeover/baseline/`.
- **Milestone C (host control integration):** core done, offline.
  - `hopdiag-ng/host/p51ctl_link.py` is the single protocol-1 host layer. 18 tests run against both the Python model and the compiled firmware control core; mutation-checked.
  - `p51ctl_experiment.py` is the aircraft-off lifecycle (6 outcome tests).
  - The GUI simulator now uses protocol 1, with four separate P/M/R/F confirmations, enforced server-side.
  - The live P51_CTRL_1 action is shown unavailable (D2).
  - Review package: see "Deliverables" below.
  - The CLI `hopdiag-usb-audit/host/p51ctl_host.py` now uses `p51ctl_link` too, so CLI and GUI share one parser. Its 22-step `--selftest first-test` gives identical step names and verdicts before and after, and it runs from the extracted package.

- **Milestone D (hardware-test readiness):** offline part done.
  - The required physical validation is consolidated into **one bench session**: `hopdiag-usb-audit/HARDWARE_VALIDATION_PLAN.md`, tool `host/p51_validation.py`, launchers `Run-Validation.ps1`/`.cmd`.
  - It covers two stages (USBCTL1, then TFIX1), with no R2 re-run and one evidence ZIP returned.
  - Quantitative criteria are set, including worst-case STATUS cost under bind load (answers §17: the 25 s first test was not adequate for timing).
  - The R2 baseline is recomputed from the preserved raw capture.
  - Offline rehearsal passes, and negative controls catch R2-rate wraps and missing confirmations.
  - **Waiting on the operator's bench session.**
- **Recovery (2026-12-21):** the operator restored `codex/p51-v13-experiment` (head `1b00123`; `779115b` and `f766ad6` verified ancestors) and the original stock-ID image (`5c2772aa…`, hash verified, at `1b00123:p51-v13/dist/`).
  - Reconciled in `takeover/P51_V13_EXPERIMENT_RECONCILIATION.md`.
  - It corrects the 20 Dec "no published build source" finding: the manifest hashes are CRLF hashes of that branch's `SGF22_nrf24l01.ino`.
  - Not merged (it would import `codex/hopdiag-tx`). The branch is the preserved record.

## Deliverables (built from this branch; deterministic)

| File | SHA-256 | Bytes | Verified |
|---|---|---:|---|
| `dist/P51-Hardware-Validation-Package.zip` | `01a1fcf109062d4b633ceee1a40ebda523320e6c3f479aa0673ede8ace6b93a9` | 293,781 | 27 files; manifest, extracted self-test both stages PASS (Linux) |
| `dist/RC-Protocol-Lab-GUI-review.zip` | `641a9e79bc4ebfd9befcc6eb284da8bf1ec16c08508de483d0255a8b9e7a26f1` | 16,211,567 | 2,249 authenticated files, extracted browser flow PASS (Linux) |
| `hopdiag-usb-audit/host/Run-Validation.ps1` | `fbd2b9caa6e18aa32ddb8019f8fa4a036b5482d632ce8bd3d813b9a62ea2500b` | 3,853 | not run: no PowerShell here |
| `hopdiag-usb-audit/host/Run-P51CTL.ps1` | `961d83b6d7894989bd244716d44da05aa7da46ab3e5e955bab01dbe866cc423b` | 1,073 | unchanged since `a08b0c0`; superseded for the bench session by Run-Validation |

## Reference images (full hashes in TAKEOVER_AUDIT §4)

| Image | SHA-256 (start) | Bytes | Status |
|---|---|---:|---|
| R2 | `e41004b8` | 63,060 | rebuilt bit-exact; reference |
| USBCTL1 | `510b8ec1` | 67,716 | bench-only; HW pending |
| TFIX1 | `b3be0d35` | 63,076 | bench-only; HW pending |
| Codex P51_CTRL_1 | `769b51ad` | 66,696 | **superseded** (TAKEOVER-D2); kept, not offered |

## Baseline test results (Linux, 2026-12-21)

| Category | Suite | Result | Establishes / does not establish |
|---|---|---|---|
| Firmware-core unit (source compiled for PC) | `test_p51ctl_firmware` | 33 OK | parser and state machine semantics; not MCU timing |
| Second-implementation differential | `test_model_vs_firmware`, `test_model_fixtures` | 1 + 2 OK | model ≡ firmware core over 3,000 streams; both could share a spec error |
| Compiled-code emulation | Phase I 9, TFIX1 9, compiled images 8, release reproduce 1 | all OK | ARM machine code behaviour in Unicorn; time is estimated |
| Historical | HOPDIAG 3.4.1 host 11, bench logs 3 | OK | reproduces historical defects in simulation |
| Host tool | `test_host_tool` | 3 OK | selftest path only |
| Executed real source (host harness) | `p51-v13/host-harness` | 43 OK | register-write fidelity vs V13; timing modelled |
| Codex GUI/host | 13 suites (experiment, workflow, recorder, simulator, runner, decide …) | all OK | simulated instruments only |
| Takeover host layer (independent devices) | `test_p51ctl_link` 18, `test_p51ctl_experiment` 6, `test_p51_workflow` 12 | all OK | host layer agrees with the compiled firmware core *and* the model; simulated time only |
| Browser | `test_gui_browser`, `test_extracted_gui_package` | PASS (2,202 files) | Linux Chrome; not Windows |
| Static verifiers | `verify_stage1`–`4`, `6` OK | | stage 3 was stale (TAKEOVER-D3), fixed |

## Reproduce

```sh
# toolchain (hash-pinned): xpack-arm-none-eabi-gcc-8.3.1-1.4-linux-x64.tar.gz  31338c3b…46597
#                          package_multi_4in1_stm32_board_v1.3.1.tar.gz       1b95420a…ffece3
pip install pyelftools unicorn pyserial playwright
GCC_BIN=<xpack>/bin BOARD=<…>/package_multi_4in1_stm32_board_v1.3.1 sh hopdiag-usb-audit/run_all.sh
python3 hopdiag-usb-audit/fw/build_variants.py --board $BOARD --gcc $GCC_BIN --out /tmp/bv --only r2 codex-ctl
(cd p51-v13/host-harness && python3 -m unittest test_firmware_harness test_bench_recorder)
python3 tools/test_gui_browser.py   # HDNG_CHROMIUM=<path> to choose a browser
```

## Exact next steps

1. Operator: the bench session in `HARDWARE_VALIDATION_PLAN.md`; return `P51-validation-evidence.zip`. Then the takeover analyses it, and any combined USBCTL1+TFIX1 candidate is considered only after both pass.
2. Offline meanwhile: §6 edge-case to test mapping (U2); Milestone E per-parameter table for the 11 SGF22 parameters (`op_slot_us` and `bind_identity` need safety review); integrate the `antigravity/hopdiag-qa` Windows findings.
3. §6 edge-case to test mapping (U2), then a timing criteria table (§17).

## Status-document map (§24)

| Required | Where |
|---|---|
| TAKEOVER_AUDIT, REQUIREMENTS_TRACEABILITY | `takeover/` |
| DEVELOPMENT_STATUS | `/DEVELOPMENT_STATUS.md` (GUI) + `hopdiag-usb-audit/DEVELOPMENT_STATUS.md` (firmware) |
| ARCHITECTURE | `hopdiag-ng/docs/ARCHITECTURE.md` |
| CONTROL_PROTOCOL | `hopdiag-usb-audit/CONTROL_PROTOCOL.md` (authoritative, protocol 1) |
| HARDWARE_VALIDATION_PLAN | `hopdiag-usb-audit/FIRST_HARDWARE_TEST.md` + `HARDWARE_VALIDATION_CHECKLIST.md` (TFIX1 procedure still to add) |
| KNOWN_LIMITATIONS, NEXT_ACTIONS | this file + TAKEOVER_AUDIT §5, §8 |
| OPEN_HYPOTHESES | `p51-v13/independent-review/P51_CAUSAL_HYPOTHESIS_MATRIX.md` (registry not yet built) |
| EXPERIMENT_REGISTRY | `p51-v13/contributor-r2-run/*.experiment.json` (registry not yet built) |
| VERIFICATION_REPORT | baseline table above; `independent-verification/` (parallel session) |
| RECOVERY_INSTRUCTIONS | Reproduce section above |

## Constraints in force

No flashing, RF, binding, motors or surface movement. No changes to production F35 firmware, releases or upstream PRs. No force-push or history rewrite. `independent-verification/` belongs to the parallel verification session; the takeover does not edit it.
