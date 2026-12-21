# DEVELOPMENT_STATUS: HOPDIAG audit → USB control (protocol 1) and TFIX1

Branch `claude/hopdiag-usb-regression-audit`. The assignment is open.

**Constraints:**
- No hardware flashed. No RF transmitted.
- R2 unchanged: `e41004b8`, rebuilt byte-identically on every run.
- No merge into the GUI, main, upstream or archived research branches.

## Images (BENCH-ONLY, HARDWARE-UNVALIDATED; source commit a08b0c0)

| Variant | SHA-256 | Bytes | Headroom |
|---|---|---|---|
| R2 (unchanged) | e41004b8…52e4 | 63,060 | 57,748 |
| control compiled out | = R2 | 63,060 | |
| **USBCTL1** (R2 + control) | 510b8ec1…d1cc | 67,716 | 53,092 |
| timer fix compiled out | = R2 | 63,060 | |
| **TFIX1** (R2 + TIMER2 fix only) | b3be0d35…f26b | 63,076 | 57,732 |

## Done in this round

1. **Restart path.** An EdgeTX RX_num change sets `CHANGE_PROTOCOL_FLAG_on` in `update_serial_data()`; `Update_All()` then calls `protocol_init()` → `SGF22_init()` → `F35_init()` → `F35_initialize_identity()`.
   - USB control raises the same flag from `loop()` idle time and supplies the preset through `p51ctl::init_preset()`. The transmitter wins on a bind or an RX_num change.
   - There is no second initialisation path.
   - SGF22 stays `OPTION_OPTION` in both new images (BIN).
   - R2 showed on hardware that EdgeTX passes option values other than 0 and 1.
2. **Control foundation** (`fw/control-src`, `P51_usb_control.h` + glue):
   - identification, capabilities, option-2 gate, ARM with PMRF and a lease;
   - requested, pending, effective and active configuration;
   - atomic SET/VALIDATE/APPLY with FNV hashes;
   - session and epoch;
   - duplicate handling with SEQ_REUSED;
   - bounded work per call;
   - link, USB, lease, option, TX and bind revocation;
   - STOP and DISARM.

   Compiled out, the image is byte-identical to R2.
3. **Tests** (run_all.sh, 80 tests, Linux):
   - 33 on the firmware core compiled for the PC;
   - a second Python implementation that agrees byte for byte over 3,000 random streams;
   - shared fixtures;
   - host-tool selftest.
4. **Phase I on compiled code:**
   - **C:** the layout-normalised ELF diff shows only `SGF22_init()` and `p51_service()` differ from R2. `SGF22_callback()`, `loop()` and the radio drivers are identical, so RF callback execution and scheduling are unchanged.
   - **C, D, E:** the compiled `p51_service()` ran in Unicorn, which covered partial writes, backpressure, interleaving of replies with logger lines, replies equal to the model, and the watchdog. Output integrity held throughout.
   - Instruction maxima: R2 logging 4,396, USBCTL1 idle +70 per call, STATUS reply 8,715 (worst).
   - **These counts are exact for the emulated paths; time is estimated.** Scaled by R2's hardware 215 µs per 4,396 instructions, STATUS is about 430 µs. The hardware measurement is the first-test LOG_TIMING.
5. **TFIX1** (separate commit, tree and image):
   - The old compare flag is cleared before CCR1 moves, and diff 0 is treated as late.
   - In Unicorn with a TIMER2 model, **R2's compiled `loop()` loses the compare** in 34 of 288 sub-tick offsets, 34 of 36 diff-0 cases, 36 of 288 wraparound cases and 508 of 2,604 injected delays. **TFIX1 loses it in none.**
   - Normal scheduling start times are identical, and late recovery keeps the phase in both.
   - The vulnerable instruction order is absent from TFIX1.
6. **Contract and handoff:** `CONTROL_PROTOCOL.md`; Codex handoff updated.
7. **Hardware package:**
   - `FIRST_HARDWARE_TEST.md`: aircraft-off, three transmitter interactions, with R2 recovery;
   - `host/p51ctl_host.py` (probe, first-test, capture with the wrap signature, `--selftest`) and `host/Run-P51CTL.ps1`.

## Corrections this round
- The first control commit (1d5af29) said "verbatim copy of R2 buildsrc", but it also carried a stray unicorn wheel. An earlier `pip download` of mine had left it in `p51-v13/buildsrc`.
  - The wheel was removed from both copies in 318755f, and the untracked file was deleted from `p51-v13/buildsrc`.
  - It was never compiled. No image changed.
  - History was not rewritten.
- The old reference model and its `vectors.json` (a93fdd1) were replaced by the firmware-derived contract.

## Not done or open
- No hardware validation of anything.
- Windows not run: the tools are pure Python and pyserial, and only the selftest path has run, on Linux.
- The emulation stubs out `usb_cdcacm_*`. Its cost is in the hardware 215 µs calibration, not in the instruction counts.
- `PARAM`, `LOG`, `EXP` and `BIND START|STOP` are specified as reserved (CONTROL_PROTOCOL.md §6–7), not implemented.
- A combined USBCTL1+TFIX1 image is deliberately not built until each has been measured on its own.

## Reproduce

    GCC_BIN=<xpack bin> BOARD=<STM32F1/1.3.1> sh hopdiag-usb-audit/run_all.sh
