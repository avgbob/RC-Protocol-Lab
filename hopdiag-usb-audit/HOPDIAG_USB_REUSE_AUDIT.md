# HOPDIAG USB-control firmware: regression audit and integration readiness

**Branch:** `claude/hopdiag-usb-regression-audit`

**Scope:** offline only. No hardware was flashed and no RF was transmitted. Every claim below is labelled with its kind of evidence:

| Label | Meaning |
|---|---|
| **SRC** | Read in source |
| **BIN** | Compiled image or ELF |
| **EXE** | Executable offline test: the 3.4.1 core compiled for the PC, or a binary check |
| **HW-HIST** | Historical bench log, F-35 bench, 2026-12-17 |
| **INF** | Inference, not established |

The R2 image is unchanged: e41004b8…652e4, 63,060 bytes (asserted in `tests/test_binary_inspection.py`).

## 1. Provenance (Phase A)

| Item | Value |
|---|---|
| Source bundle | `research/F35_SGF22_FINAL_20261217/firmware/hopdiag_diag_branches_incremental_from_V11.bundle`. Prerequisite 53c42b2f (V11 = original 7c1116f9). ID map: `firmware/COMMIT_ID_MAP.tsv` |
| Branches (re-issued IDs) | f35-hopdiag ab81304 (3), 31 a60abaa, 32 a8e4227, 33 34677e3, 34 fabeb96, 341 **b051bf22** (original 0acc1a85) |
| 341 change vs V11 (`Multiprotocol/`) | F35_hopdiag_core.h +1479, SGF22_nrf24l01.ino +305, Telemetry.ino 6 lines, XN297_EMU.ino 9 lines. **Multiprotocol.ino unchanged** (SRC) |
| Images | 13 HOPDIAG/V11REF images plus R2. SHA-256, size, ELF hash and headroom for each: `results/binary_inspection.json` |
| Toolchain | xPack arm-none-eabi-gcc 8.3.1-1.4, multi4in1 STM32F1 core 1.3.1, `bootloader_20.ld`, flags `firmware/build/flags.sh`, kit core objects `kit_core_objects.tar.xz` |
| **Rebuild** | `mkdiag_usb.sh` on hd/341 with the kit objects produces HOPDIAG341_USB.bin **byte-identical** to the archived image (b543dba4…1a19) (EXE, this audit). The other images were not rebuilt here; PROVENANCE.md in the research tree records their CI or local origin |
| Receiver sources (Phase J) | `receiver-sources/` holds Silverware (BoldClash b07bc63f), LiteSilverware (ea17cf7f) and RX_Bayang_Servo (4f1afd18) as verified git bundles. These are Bayang-family receivers only; see its README |

## 2. Capability inventory

Commands start in 3.2. Per the source comments, 3.3 adds INIT AUTO, 3.4 adds IDENT3, SR and TMAP, and 3.4.1 adds ROW. Only those four images contain the command strings (BIN). HOPDIAG3_USB and 31_USB stream the log but accept no commands.

| Verb | Effect | Radio or RF consequence |
|---|---|---|
| PING, STATUS, DUMP, TOURS 0\|1 | Read-only, or output volume | None |
| SET mode/ident/order/timing/rounds/comp/passes/gap | Experiment configuration; refused while busy | None until START |
| START / STOP / RESET / RETRY | Run, stop or reset the measurement state machine | Changes traversal order, timing gaps and suppressed slots of a **live link** |
| OWN, BIND n, IDENT3 h h h | Choose or define the identity, then rebind | **Restarts acquisition (A0/A1 bind packets) with no transmitter action** |
| ROW 0..4\|A | Hop row of the custom identity, applied at the next tour **without rebind**, allowed in LIVE | Changes the hop row of a live link |
| SR, TMAP | Frozen gaps (≤5,000 ms) and targeted cuts | Suspends transmission for that long; the receiver goes to failsafe by design |
| MOTORS_DISCONNECTED CONFIRMED, INIT [AUTO] | Opens a 15 s throttle window (radio throttle passed, capped at 51/255), or the **module generates throttle 30 for 600 ms** | **Non-zero throttle from a USB command** |
| ACT YES\|NO | Operator annotation | None |

Outside INIT, the throttle byte is forced to zero (SRC `sgf341.ino:221`; EXE `test_throttle_zero_without_init`). The automated modes override aileron, elevator and rudder with module values (SRC core 916–926).

## 3. Build audit (Phase B)

- **The R2 template-splice defect is absent.**
  - `merge.py` concatenates every `.ino` of the actual checkout, `Multiprotocol.ino` first (SRC).
  - Every image's protocol table decodes to the configured protocols (BIN).
  - 341_USB rebuilds byte-identically (EXE).
- **`--warn-unresolved-symbols` (demotes unresolved symbols to warnings): no effect in these images.**
  - Every image, R2 included, has the same 17 undefined symbols: weak `__irq_*` vectors for peripherals the STM32F103 lacks (BIN, EXE).
  - The flag stays a latent process risk for future edits. Any integration build must fail on any undefined symbol other than these 17.
- **Static prototype lists** (`protos.txt`, `protos_usb.txt`) are a latent risk.
  - A new function without a prototype fails the compile, which is safe.
  - A changed signature with a stale prototype fails as a conflicting declaration, also safe.
  - No silent-miscompile path was found (INF from C++ rules; no counter-example built).
- **Option type.**
  - In every HOPDIAG image, SGF22 is `OPTION_NONE`: EdgeTX offers no option field.
  - In R2 it is `OPTION_OPTION` (BIN).
  - Reusing the HOPDIAG build kit unchanged would lose the R2 logging switch, so integration must keep R2's table entry.
- **Flash headroom** against the 120,808-byte limit: 341_USB 27,592 bytes; R2 57,748 bytes (BIN). The full 341 core (≈30 KB) would fit in R2, but the design below needs far less.

## 4. Scheduler audit (Phase C)

- **The TIMER2 lost-compare sequence is present in every image** (BIN, EXE `test_scheduler_race_sequence_in_every_image`):
  - all 6 HOPDIAG versions in both variants;
  - V11REF;
  - R2.

  The sequence is `str CCR1; movw 0x1E5D; str SR; ldr CCR1; ldr CNT`, the same instruction sequence identified in R2's `loop()`.
- **Historical hardware evidence (HW-HIST)** from `tools/historical_overrun_scan.py`, output `results/historical_overruns.json`:
  - The 3.3-usb session `raw_20261217_123617.log` (109.9 min) has 4 events. In each, two adjacent slots have SEND-to-SEND deviations of +324…327 µs and +32,441…32,443 µs, summing to **32,767–32,768 µs: one TIMER2 revolution**.
  - No such event appears in 3.2-usb (66.7 min across 4 logs), 3.4-usb (53.8 min) or 3.4.1-usb (58.2 min).
  - O records are capped at 4 per service call, so these counts are lower bounds.
  - **The lost compare occurred on hardware in HOPDIAG 3.3.** This is an inference (INF) from an exact one-revolution signature; no timer register was captured.
  - Being absent from the other sessions does not show they are immune.
- **HOPDIAG adds callback work.**
  - `F35_hd_service()` runs **inside the RF callback** after LISTEN. It does:
    - USB intake (≤64 bytes, one line);
    - command execution;
    - one T/D formatting step;
    - a statistics job budget of `JOB_ELEMS = 1536` element operations ("~0.5 ms" by source comment; not measured);
    - a 64-byte USB copy.
  - `t_flush()` runs **every** pending formatting step at a state change (SRC core 386, 452), which is not bounded per call.
  - Hardware SEND deviations above 50 µs (`ovr_total`): 423 in 46.5 min (3.2), 1,404 in 109.9 min (3.3), 49 in 53.8 min (3.4), 23 in 45.5 min (3.4.1). HW-HIST, cumulative counters from the J lines.
  - R2's `p51_service` runs in `loop()` idle time with a 1.5 ms guard and never inside the callback (SRC). **Do not reuse HOPDIAG's in-callback placement.**
- No scheduler fix is made in this audit, per the instruction. The race is listed as present in the defect matrix (S-1).

## 5. USB transport audit (Phase D)

Executable results come from `tests/test_hopdiag_host_protocol.py` (11 tests, all pass). They run the unmodified 3.4.1 core through the project's simulator. A test checks that the simulator's intake is token-for-token the firmware glue's `F35_hd_host_input`; the only difference is the `Serial` guard.

| ID | Finding | Evidence |
|---|---|---|
| T-1 | **A reused sequence number with a different command is acknowledged with the old OK and not executed.** Duplicate detection compares only the number. A host that restarts at seq 1 after reconnecting gets false acknowledgements | EXE |
| T-2 | Checksum, syntax and length errors are acknowledged with host seq **0**, so the host cannot tell which request failed | EXE |
| T-3 | 8-bit XOR checksum, with lowercase hex accepted. Weak, but adequate over USB CDC (which has its own CRC) | EXE, SRC |
| T-4 | At most 64 bytes in and one line executed per service call (one flight slot) | EXE |
| T-5 | No liveness watchdog. A disconnect only stops output: `!Serial` drops it and counts the drops. Running experiments, frozen-gap schedules and the INIT window carry on | SRC (no host-liveness state in core or glue) |
| T-6 | Acks carry no firmware ID, session, epoch, config hash or experiment ID (PING returns the version only; STATUS returns the version and build) | SRC, EXE |
| T-7 | Output ring of 2,048 bytes, drained 64 bytes per service call, non-blocking. Drops are counted (`F35_hd_dropcount`) | SRC |
| T-8 | Parse cost per line: bounded (≤63 characters, ≤6 tokens, constant work per verb). Not measured on hardware | SRC, INF |

R2 by comparison:
- has no USB input at all;
- has a 64-record event ring, `SESSION`/`EPOCH` markers, window counters, and output only from `loop()` (SRC).

## 6. Radio-state audit (Phase E)

| ID | Finding | Evidence |
|---|---|---|
| R-1 | USB BIND, OWN and IDENT3 take effect at the next FLIGHT_SEND through `F35_hd_set_identity`, `SGF22_RF_init`, RX address and `F35_ACQUIRE_SEND_A0`. This is the **same path as a radio bind** (safe initialisation used), but it is **started by USB alone** while the module is otherwise idle | SRC 739–747; EXE `test_bind_from_usb_starts_reacquisition` |
| R-2 | ROW changes the transmitted hop row of a live link at a tour boundary without rebinding. Receiver desynchronisation is intended | SRC |
| R-3 | INIT AUTO makes the module send throttle 30 (≤51 cap) for 600 ms with the radio stick at minimum. It is gated by an operator USB assertion ("motors disconnected", valid 30 s) and low radio throttle | EXE `test_init_auto_makes_module_generate_throttle` |
| R-4 | Frozen gaps left the nRF24 powered down. In 3.4 the first packet after a gap timed out 72/72, and in 3.3 15/15 with 64 ms gaps. The 3.4.1 wake (PWR_UP 5 ms before resume, empty FIFO, CE held active) gave TX complete at 520 µs in 21/21 L records. Flight slots after about 2.7 ms of power-down time out rarely: 3.2 about 25, 3.4.1 1.6 per 100k | HW-HIST (findings documents and raw logs) |
| R-5 | The wake leaves the radio in standby-II with CE active and an empty FIFO. That relies on the FIFO staying empty | SRC |

R-4 is the closest historical hardware evidence for the **R2 A0 alternation mechanism**: TX start-up latency grows with power-down duration (H-R1b). It is an inference for R2 itself; no R2 radio-state capture exists.

## 7. Differential tests (Phase I)

| Case | Status |
|---|---|
| A historical HOPDIAG vs B R2 | **Done** (BIN/EXE): same scheduler sequence; transport differs (§5); option type differs (§3); throttle path differs (HOPDIAG forces 0/caps; R2 passes the radio throttle) |
| C R2 + control compiled in, disabled | **Not executed.** No control build exists yet. Acceptance: protocol table, `loop()` scheduler sequence and the RF-path functions (`SGF22_callback`, `F35_*`) identical to R2 by function diff (`fndiff.py` method), and no new code reachable from the callback |
| D enabled, idle / E active | **Not executed.** They need the build and bench hardware (checklist in `HARDWARE_VALIDATION_CHECKLIST.md`) |

## 8. Conclusions

1. HOPDIAG's **command grammar, checksum framing and parser shape** are reusable, with T-1, T-2 and T-6 corrected.
2. **Must not be reused:**
   - in-callback service placement;
   - INIT and INIT AUTO throttle generation;
   - control-surface override;
   - ROW, SR and TMAP live-link manipulation;
   - BIND/IDENT3 without RF authorisation.
3. The scheduler race is present in every image examined and has a probable hardware occurrence in HOPDIAG 3.3. It needs its own fix and experimental build, separate from USB integration.
4. Design and specification: `INTEGRATION_DESIGN.md`. Matrix: `KNOWN_DEFECT_REGRESSION_MATRIX.md`. Handoff: `CODEX_HANDOFF.md`.
