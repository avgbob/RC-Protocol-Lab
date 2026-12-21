# Next steps

## Before bench steps T3/A with USBCTL2

1. On the radio, confirm the test model has **autobind off** (R-04, U-6). Add this as a precondition in `HARDWARE_VALIDATION_PLAN.md`.
2. Change the operator note and the host behaviour. The bench should not expect a STOP sent right after an APPLY to prevent the restart; if the APPLY is already in flight, it can cause two restarts (R-01).
3. Use the package as verified: `b6b64ab66410463d321d6ef551a3b1f1a489042ff8a034050686280ca9f05041`.

## For the primary takeover session (corrections; not done here)

| Priority | Item | Finding |
|---|---|---|
| 1 | Parametrise the F001 tests over `s=`, `e=` and fw-id widths so that the reply length crosses 64 bytes. Restate the guarantee ("a revocation processed before the next `Update_All`") | R-01 |
| 2 | Decide autobind handling: refuse ARM (`AUTOBIND`) or document a precondition. Extend `test_restart_invariant.py` to returns inside `protocol_init` | R-04 |
| 3 | c3x: re-base `cut` when `stale_left() > data_available()` (masked) | R-02 |
| 4 | c3x: set `need_hello` and clear duplicate memory when the host is seen absent | R-03 |
| 5 | Restate the timing figure as the maximum over states (9,315 / 9,643 instructions) | R-05 |
| 6 | Document the last-command-only duplicate memory as a host obligation | R-07 |

After items 3–4, re-run on the new c3x:
- `tools/adv_cases.py`;
- `repro_usbctl1.py`;
- the IV `run_regression.sh`.

A2, A3 and A1 should pass. Then re-review.

## Evidence still missing

- On hardware: per-call service time with the TI images (U-1); A0/RF behaviour across a control restart.
- A USB capture of DTR sequences at enumeration on the operator's OS (U-4).
- Executing libmaple's own ISR code in the emulator instead of stubs (U-2, U-3).
- The 4 browser suites (they need Playwright) and `verify_stage6` (it needs the `DIY-Multiprotocol-TX-Module` checkout at 0030585a). These are outside the firmware scope, but needed for a full combined PASS.
