# Review package: instrumented timing builds and the hardware timing criteria

Independent reviewer, no conversation access. Repository `avgbob/RC-Protocol-Lab`, branch
`claude/unified-protocol-lab-takeover`, commit in `MANIFEST.json`. Offline only.
Verify the bytes first: `python3 review-packages/verify.py timing-instrumentation`.

## Under review

**Four instrumented builds**, measurement only (never candidates):

| Build | SHA-256 prefix |
|---|---|
| R2-TI | `20f286c9` |
| TFIX1-TI | `7a81a75e` |
| USBCTL2-TI | `3ab1641f` |
| c3x-TI | `cea5b892` |

Full hashes are in the manifest. They were built by `takeover/timing/apply_timing_instr.py` (identical hooks in each tree).

**The criteria** that `hopdiag-usb-audit/host/p51_validation.py` applies to their hardware captures: M1–M12, L1–L7,
and the overhead guard.

## Reproduce

```sh
python3 hopdiag-usb-audit/fw/build_variants.py --board $BOARD --gcc $GCC_BIN --out /tmp/ti     # references asserted unchanged
python3 hopdiag-usb-audit/fw/build_variants.py --board $BOARD --gcc $GCC_BIN --out /tmp/ti --only r2-ti tfix-ti ctl-ti ctl3x ctl3x-ti
python3 takeover/timing/compare_compiled.py --dir /tmp/ti --tc $GCC_BIN            # known answer: 4 x PASS; only 3 functions differ
python3 takeover/timing/test_ti_emulated.py --dir /tmp/ti --nm $GCC_BIN/arm-none-eabi-nm   # ALL PASS
python3 takeover/timing/measure_overhead.py --dir /tmp/ti --nm $GCC_BIN/arm-none-eabi-nm   # +45 / +18 / +21 instructions
python3 hopdiag-usb-audit/tests/test_validation_tool.py                                  # OK
python3 hopdiag-usb-audit/host/p51_validation.py --selftest --stage timing-all --out /tmp/v
```

## Claims and their status

| Claim | Status |
|---|---|
| With the option off, R2, TFIX1 and USBCTL2 rebuild byte-identical | observed (asserted in the build) |
| Only `p51_service`, `p51_note_callback` and the USART2 handler change | observed (masked disassembly; negative control R2 vs TFIX1 shows `loop()`) |
| Probe cost: 45 instructions per service call, 18 at RF-callback entry, 21 per USART2 byte | observed in emulation; µs figures are **estimates** |
| R2 hardware data: between-run noise in the median of per-window service max is ±5 µs (95 %) | observed (preserved capture `usb.raw`, bootstrap) |
| M11: the paired per-window TIMER2 − DWT difference isolates the probe cost | **inferred** (both maxima come from the same call; unproven on hardware) |
| DWT CYCCNT counts core cycles at 72 MHz on this STM32F103 | **assumed** (standard Cortex-M3; `TI_INFO` reports it) |

## Challenge these

1. Can the per-window maxima of TIMER2 and DWT come from **different** calls? Then M11 is not paired.
2. Is ±15 µs the right gross guard? Is the 3 µs clock-agreement criterion (M5) achievable given TIMER2's truncation to whole µs?
3. Does the 30 ms long-gap threshold miss lost compares in any SGF22 state? Could it false-positive on a legitimate pause that `p51_skip_late` does not cover?
4. Is the 18-instruction probe at RF-callback entry acceptable for the RF schedule?

## Criteria

- **Accept the builds as measurement instruments** if the references reproduce, only the instrumented functions differ, and you agree M11 measures what it claims.
- **Reject** if any reference hash changes, or an unexpected function differs.
