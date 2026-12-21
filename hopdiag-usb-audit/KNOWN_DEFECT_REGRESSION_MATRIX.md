# Known-defect regression matrix: historical HOPDIAG vs R2

**Status values:** Confirmed present / Confirmed absent / Not applicable / Unresolved.

**Evidence types** are kept separate:

| Label | Meaning |
|---|---|
| SRC | Source |
| BIN | Compiled image or ELF |
| EXE | Executable offline test |
| HW-HIST | Historical bench logs |
| HW-NEW | New hardware measurement. **None in this audit** |
| INF | Inference |

| ID | Defect | Historical HOPDIAG (3.x USB) | R2 | Evidence |
|---|---|---|---|---|
| B-1 | Template splice drops `.ino` content (R2 build defect, fixed at f8055a8) | Confirmed absent | Confirmed absent (fixed build) | SRC `merge.py`; BIN protocol tables; EXE 341_USB rebuild byte-identical |
| B-2 | Unresolved symbols hidden by `--warn-unresolved-symbols` | Confirmed absent. Only 17 unused `__irq_*` weak vectors | Confirmed absent (same 17) | BIN `nm -u`; EXE `test_undefined_symbols_only_unused_irq_vectors` |
| B-3 | SGF22 option field unavailable (`OPTION_NONE`) | Confirmed present (by design: no option use) | Confirmed absent (`OPTION_OPTION`) | BIN |
| B-4 | Stale static prototype list | Unresolved (latent; no instance found; the safe failure mode is a compile error) | Not applicable (different build) | SRC, INF |
| S-1 | TIMER2 lost compare: CCR1 written, SR cleared, `diff==0` spins one revolution (32,768 µs) | Confirmed present (compiled sequence) | Confirmed present (compiled sequence) | BIN, EXE `test_scheduler_race_sequence_in_every_image` |
| S-1h | S-1 observed on hardware | Unresolved. Probable in 3.3: 4 events with adjacent-slot deviations summing to 32,767–32,768 µs; none seen in 3.2, 3.4 or 3.4.1 (lower-bound counts) | Confirmed present in R2 capture (Phase 5, 152 wraps) | HW-HIST, INF |
| S-2 | Lateness metric conceals the lost compare | Not applicable. HOPDIAG measures SEND-to-SEND on `micros()`, which does see it | Confirmed present (Phase 5) | SRC |
| S-3 | Diagnostic work inside the RF callback | Confirmed present (`F35_hd_service` after LISTEN; `t_flush` unbounded at state changes) | Confirmed absent (`loop()` idle only, 1.5 ms guard) | SRC |
| R-1 | Power-down to TX start-up latency grows with power-down time | Confirmed present on hardware: frozen gaps ≥16 ms give 72/72 first-packet TX timeouts (3.4); the 5 ms wake fixes it (21/21) | Unresolved: A0 alternation explained by this mechanism (INF, Phase 5); no R2 capture of start-up time | HW-HIST, INF |
| R-2 | DONE → listen → TXRX_OFF (CONFIG=0) power-down between A0s | Confirmed present (acquire path unchanged from V11; TXRX_OFF after LISTEN) | Confirmed present | SRC |
| R-3 | USB command starts RF re-acquisition without a transmitter action | Confirmed present (BIND, OWN, IDENT3) | Confirmed absent (no USB input) | SRC, EXE |
| R-4 | USB command changes throttle | Confirmed present (INIT AUTO: module-generated throttle 30 for 600 ms; INIT: radio throttle capped at 51) | Confirmed absent | EXE |
| R-5 | USB command changes a live link's hop row or timing | Confirmed present (ROW, SR, TMAP, START) | Confirmed absent | SRC |
| T-1 | Duplicate detection by seq only (a different command with a reused seq gets a false OK) | Confirmed present | Not applicable (no input) | EXE |
| T-2 | Framing errors acknowledged with seq 0 | Confirmed present | Not applicable | EXE |
| T-3 | No disconnect watchdog | Confirmed present | Not applicable | SRC |
| T-4 | No session, epoch or config hash in acks | Confirmed present | Not applicable (R2 has SESSION/EPOCH log records but no acks) | SRC |
| P-1 | 0x26 byte-1 preset | Not applicable (F-35 identities) | Confirmed absent (no 0x26 in R2 SGF22 source) | SRC |
| P-2 | R2 preset table (RX00–RX09) differs between source and image | Not applicable | Confirmed absent: the image's `p51_configs` (0x08010cae, 70 bytes) matches the source row for row | BIN |

No HW-NEW evidence exists. Every hardware statement above is historical, from the F-35 bench on 2026-12-17.

## Status in the new BENCH-ONLY images (offline evidence only; no hardware)

| ID | USBCTL1 (`510b8ec1`, R2 + control) | TFIX1 (`b3be0d35`, R2 + timer correction) | Evidence |
|---|---|---|---|
| S-1 lost compare | Confirmed present (scheduler unchanged by design) | Confirmed absent in compiled code under emulation: 0 of 288 sub-tick offsets, 0 of 2,604 injected delays, 0 wraparound cases. R2's compiled loop() loses the compare in 34 of 288 offsets and 508 of 2,604 delays | EXE `test_timer_fix.py` (Unicorn + TIMER2 model); BIN instruction order |
| S-3 work in the RF callback | Confirmed absent: only `SGF22_init()` and `p51_service()` differ from R2; `SGF22_callback()` and `loop()` identical | Not applicable | EXE `test_phase_i.py` (layout-normalised ELF diff) |
| T-1 seq reuse acknowledged falsely | Confirmed absent (`SEQ_REUSED`) | Not applicable | EXE (firmware core, model, compiled code) |
| T-2 framing errors with seq 0 | Confirmed absent (seq echoed) | Not applicable | EXE |
| T-3 no disconnect watchdog | Confirmed absent (2 s link, USB, lease, option, TX, bind) | Not applicable | EXE, including compiled code |
| T-4 no identity in acks | Confirmed absent (fw, exp, cfg, s, e) | Not applicable | EXE |
| R-3 USB-started RF | Confirmed absent outside the existing protocol restart, which runs only after option 2, ARM with PMRF, VALIDATE and APPLY with a matching hash; BIND is `UNSUPPORTED` | Not applicable | EXE |
| R-4 USB throttle | Confirmed absent (no channel code changed: `SGF22_callback()` identical) | Not applicable | EXE |
| R-5 live hop or timing changes | Confirmed absent (presets RX00–RX09 only, at restart) | Not applicable | EXE |
