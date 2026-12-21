# Hardware readiness: USBCTL2 corrective package (2026-12-21)

## Verdict: NOT READY FOR HARDWARE

The offline evidence is complete. What blocks hardware is the review process, not a known defect:
1. **Separate review not done (blocking).** The same session designed, implemented and verified USBCTL2. It also continued the interrupted independent session. The operator's rule applies: no firmware is accepted on that basis. A separate reviewer (a fresh session or a human) must review the items below.
2. **Timing instrumentation: resolved offline (2026-12-21).**
   - The instrumented builds exist: R2-TI `20f286c9…`, TFIX1-TI `7a81a75e…`, USBCTL2-TI `3ab1641f…` (`takeover/timing/TIMING_INSTRUMENTATION.md`).
   - They measure per-call deadline margin, service wall and exclusive time, USART2 interrupt share and lost compares directly.
   - They are steps T1–T3 of the one bench session. They are measurement builds, not candidates, and they do not change this verdict.
   - Like the rest of the session, they need the operator's authorization to operate hardware.

## Images

| Image | SHA-256 | Bytes | Status |
|---|---|---:|---|
| USBCTL2 (c2) | `5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2` | 67,916 | candidate. Source `765e009` (clean); two builds identical |
| USBCTL1 (c1) | `510b8ec18043cf885cc2b214fd402e7f6e239dc70f053851b131fee122d1d1cc` | 67,716 | **SUPERSEDED FOR HARDWARE**. Preserved in `fw/images/ctl-on`; rebuilds bit-exact from `ac04210` (release test) |
| TFIX1 | `b3be0d3549e1cc2467e16f4c4c9e8a101b8d378d749ebb320289f8f16557f26b` | 63,076 | unchanged and isolated. Not combined with USBCTL2 |
| R2 | `e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4` | 63,060 | reference. USBCTL2 compiled out is byte-identical to it |

## Evidence, by kind (§19 labels)

| Requirement | Evidence | Kind |
|---|---|---|
| IV-F001 fixed (no restart after a same-pass revocation) | 44 firmware-core tests; compiled-image repro (STOP, DISARM, HELLO); IV `test_F001`; validation tool U3b selftest | source tests + compiled-code emulation, **self-check** |
| IV-F001 premise | `test_restart_invariant.py` (mutation-checked lexer). It agrees with IV round 2's separate bind-bit enumeration | static analysis; two methods, same author for one of them |
| IV-F002 fixed (scope, no storm) | firmware-core tests (refusal; storm stopped); compiled repro on Bayang (c1: 51 restarts in 0.5 s; c2: 0); IV `test_iv_scope.py` 336 combinations | emulation, **self-check** |
| IV-F003 fixed (replays) | firmware-core tests; host test (replay marked, current fields); compiled repro | emulation, **self-check** |
| IV-F012 fixed (stale input) | libmaple source (`usb_cdcacm.c:447`, `usbReset`); firmware-core tests (stale discarded, new host served); compiled repro with a **libmaple-faithful stub** | source + emulation, **self-check** |
| No new RF-path code | Phase I: only `SGF22_init()`, `p51_service()` differ; added functions are control and libc only | compiled-code analysis |
| Model ≡ firmware | 3,000 streams, 305,465 calls, extended generator (mutation-checked) | independent-implementation differential (same author) |
| IV suite | `run_regression.sh` with `ELF=c2`: PASSED. IV differential: 400 streams, 0 disagreements | IV's methods run by the implementing session: **self-check** |
| Radio ownership: RX change, Option 2 veto, bind, STOP, lease, reconnect | firmware-core tests; host-layer tests on two devices; bench checks U3, U5 and U6 prepared | offline; **hardware pending** |
| Timing | Exact instruction counts: STATUS 8,976 (c1 8,411) (correction, independent review R-05: 8,976 is one state; the maximum per call over all states is 9,315 for c2, 9,643 for c3x r1, 9,696 for r4/r5; for USBCTL3 see takeover/verification/USBCTL3_REPORT.md §5); about 130–600 µs estimated against the 1,500 µs guard | emulation; **hardware pending** (U4b, U4f, U4g) |

**Emulator USB stubs (corrected 2026-12-21):** `emu_service.Emu` and IV `iv_ctl_emu` used to stub `usb_cdcacm_data_available()` as 0 while no host was attached, which hid IV-F012. Both now return the ring count, as libmaple does. Reconnect guarantees and non-guarantees: `takeover/verification/DTR_RECONNECT_GUARANTEES.md`.

## What the separate reviewer should do

The self-contained brief for a fresh reviewer is `takeover/REVIEWER_HANDOFF_USBCTL2.md` (environment, rebuild, defect reproductions, commands, mutation table, limitations, assumptions, questions). The reconnect analysis it asks about is `takeover/verification/DTR_RECONNECT_GUARANTEES.md`. The summary below is kept.

1. Read the c2 diff: `git diff c849ade~1 765e009 -- hopdiag-usb-audit/fw/control-src`. Check the invariant argument in the glue comment, and judge the read-only re-execution choice (it differs from the IV patch).
2. Run, on a clean clone:
   - `ELF=<c2 elf> sh independent-verification/run_regression.sh` (IV branch);
   - `takeover/verification/repro_usbctl1.py` on both images;
   - `hopdiag-usb-audit/run_all.sh` (122 checks).
3. ~~Fix the two emulators' USB stub~~: done 2026-12-21. `emu_service.py` and `iv_ctl_emu.py` now return the ring count without a host, as libmaple does (DTR document §5).
4. Approve or reject `dist/P51-Hardware-Validation-Package.zip` by hash.
