# Regression and integration results (exact commands, SHAs, logs)

**Environment.**
- Toolchain: xPack `arm-none-eabi-gcc` 8.3.1-1.4; board package STM32F1 1.3.1.
- Python 3.13; Playwright with `/usr/bin/google-chrome`.
- No serial port, hardware or RF.
- `logs/combined_logs.tar.gz` holds every suite log of the three runs below (ELF scratch files excluded).

| Run | Tree | Command | Result |
|---|---|---|---|
| A | frozen Codex `483d9e249d7e…` (clean worktree) | `GCC_BIN=… BOARD=… sh takeover/run_combined_regression.sh /tmp/alrev/combined_483d9e2` | **39 PASS, 2 FAIL**: `review_manifests` (stale usbctl manifest on the base), `verify_stage6` (no external checkout). Reproduces Codex's claim. `logs/SUMMARY_combined_483d9e2.txt` |
| B | candidate `967f26c3897674c694834426989e18ba3d9b3c4b` (clean worktree) | same → `/tmp/alrev/combined_967f26c` | **39 PASS, 2 FAIL**, the same two inherited failures. `review_manifests` fails only on `usbctl-comparative`, not on any file this branch changes. `logs/SUMMARY_combined_967f26c.txt` |
| C | **integration merge** `b362111f6ffc…` = candidate `38ad12bea47b…` + takeover `2b9cbe2` (local scratch merge; not pushed, not merged anywhere) | same → `/tmp/alrev/combined_integ`, plus `P51_MULTI_REPO=/tmp/DIY-Multiprotocol-TX-Module python3 verify_stage6.py` with `avgbob/DIY-Multiprotocol-TX-Module@0030585a` fetched read-only | **44 PASS + `verify_stage6` re-run PASS = 45/45.** No merge conflicts. `logs/SUMMARY_combined_integration_b362111.txt`, `logs/verify_stage6_rerun_integration.log` |

**The four alignment suites added to the combined regression** (in run C):

| Suite | Result |
|---|---|
| `test_alignment` | 15 OK |
| `test_alignment_regressions` | 33 OK |
| `test_bind_alignment` | 9 OK |
| `test_alignment_gui` | 5 OK (Chrome) |

`test_experiment_dual` (3), `test_experiment_live` (6), `shared_contracts`, `ux_workflows`, `app_gui`, `gui_browser`, `extracted_gui_package`, `test_hosted_browser` and the HOPDIAG differential all pass.

**Skips.** None in run C.

**Inherited, not caused by this branch:**
- run A/B `review_manifests`: fixed on the takeover by `3c617d0`;
- run A/B `verify_stage6`: environment only.

**Not run here:** any physical or hardware test, by instruction.

**Other executed checks (outputs in `results/`):**
- `review_probes.py` vs frozen `483d9e2`: 5 PASS / 21 FAIL (`probes_483d9e2.json`).
- `iv_align_check.py`: byte-identical to Codex's `corrected_reproduction.json` (`iv_align_check_483d9e2.json`).
- `synthetic_validation.py --trials 300`: `synthetic_validation.json`.
- `investigate_host_latency.py`: `host_latency_investigation.json`.
- `investigate_a0_sequence_context.py --trials 150`: `a0_sequence_context.json`.
- A048 grid residuals: `a048_grid_residuals.json`.

**Coordination.**
- This branch changes no firmware, no USBCTL3 file and no review-package manifest.
- After merging into the takeover, `tools/build_review_packages.py --check` already passes (run C), so primary Claude need not regenerate the manifests.
- The only shared-file change is four entries added to `takeover/run_combined_regression.sh`.
