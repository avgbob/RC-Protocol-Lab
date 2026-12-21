# HOPDIAG-NG roadmap: host-controlled receive-only collection (re-prioritised 19 Dec 2026, evening; single-instrument-first 21 Dec, see `../../SINGLE_INSTRUMENT_ARCHITECTURE.md`)

**Decision.** Development centres on the dedicated, host-controlled, receive-only IRX4 firmware (`firmware/irx4_rx`,
`hdng-rx`). The application configures its own receive settings, acquires evidence, analyses it and chooses the next
receive-only experiment within the instrument's capabilities. Sonoff ZBDongle-P / MPM-v2 stays a first-class optional
instrument driven by the same discovery engine.

**Reason.** The operator's physical F35 capture with the XN297Dump AUTO recorder (19 Dec) exposed the limits of a
discovery procedure that the radio controls from outside:
- the receive settings are chosen by the dump tool, not by the application;
- the application cannot follow up on what it sees.

The recordings and notes from that session are **not yet in the repository**. They should be added as a regression
reference (section 4), not as assumptions.

**The XN297Dump recorder is legacy.** It is kept as a collection option and frozen at capture-check spec 2.1.0 and the
test package `HOPDIAG-NG-Toy-Aircraft-Recorder-2.1.0-test (3).zip`. It is not expanded. Its capture check
(`host/hdcoll/capture_check.py`, spec and golden vectors) is reused below for per-acquisition checks.

This file supersedes `docs/beta/BETA_STATUS.md` §A4 as the roadmap. BETA_STATUS remains the record of results.

Fixed rules: no automatic flashing, no RF transmission, operator approval for every hardware step. Grok and Codex
investigations are referenced, not repeated (section 5).

---

## 1. Status by component

Legend: **Done** = implemented and tested offline (simulation, replay, emulator). **HW** = needs hardware
validation; nothing below has run on an IRX4 with `hdng-rx`. **Missing** = not implemented.

### 1.1 Build and firmware identity

| Item | Status | Evidence / where |
|---|---|---|
| `irx4_rx` source, 0.2.1-candidate | Done | `firmware/irx4_rx`. Receive guard, four-chip receive paths, CYRF DSM bind (`5ec1fb9`), HOPDIAG 3.4.1 non-blocking USB ring (`97f4a55`) |
| Arduino linkage correction (`static` removed from `out_free` / `out_flush`) | Done | `0f71b87`. Source byte-identical (CRLF) to Codex's successful compile `a923ac93…`; see `results/irx4_build_linkage_fix/README.md` |
| Compile on Windows, CLI 1.5.1 + `multi4in1:STM32F1@1.3.1` | Done once (Codex, diagnostic copy) | `codex/hopdiag-tx` `90a096b` / `951cbdb`, image `05b46c39…` (25,960 B, unsigned inspection) |
| Reproducible Windows compile of the published commit | **Done (M0, Codex `973a53a`)** | Two unchanged-source builds of `23af1fe` gave identical 25,960-byte images, SHA-256 `05b46c39…829a86` (`results/irx4_build_23af1fe/HANDOFF.md`). The image stays **unsigned and inspection-only** until H1 / V4–V9 pass. Linux and macOS have still never been built |
| C firmware simulation in the build environment | **Outstanding** | `test_irx4_firmware_sim.py` was skipped on Windows (no C compiler). It passes with gcc in this Linux workspace, which does not replace running it in the build environment |
| Command parity (11 verbs: firmware, host allowlist, simulator) | Done (Codex) | Says nothing about timing, RSSI calibration, USB loss or CYRF reception |
| Build metadata / footer policy, `do_version` root cause, EdgeTX acceptance | Done (Grok) | `HOPDIAG_RX_FIRMWARE_COMPATIBILITY_INVESTIGATION.md` §4–7: unsigned image, flashed over USB DFU, never through the radio menu |
| Firmware identification on the port | Done (sim, pty) | `host/irx4/identify.py`: UNIDENTIFIED / TRANSMIT-CAPABLE / RECEIVE-ONLY. RECEIVE-ONLY only from the `info` reply. HOPDIAG 3.x and MULTI debug builds are recognised |

### 1.2 Flashing and recovery

| Item | Status | Evidence / where |
|---|---|---|
| Flash route (USB DFU, `1EAF:0003`) and restore of flight firmware | Procedure Done; **HW** | `docs/hardware/IRX4_VALIDATION_SEQUENCE.md` §5; Grok §7.3 |
| Zero-RF bootloader and USB smoke test (stop-gate) | **HW** | Grok §8.2. It names the older 25,024 / 25,048-byte images: run it with the **0.2.1 rebuild's hash** |
| Return to HOPDIAG 3.4.1 / flight firmware over USB only (no BOOT0) | **HW** | Part of the stop-gate. Keep the current module image and its hash before the first flash |

### 1.3 USB communication

| Item | Status | Evidence / where |
|---|---|---|
| Firmware output path | Done (sim); ring HW-proven in HOPDIAG 3.x | `irx4_rx.ino` `hal_write` / `out_flush`; drops reported as `usbdrop=` in `info` |
| Host link, receive-only command allowlist, transcript format | Done (pty, firmware-core pipes) | `host/irx4/link.py`; `test_irx4_firmware_sim` §4 drives the C firmware core as the module |
| Port-open safety (no 1200-baud touch, no "1EAF") | Done (source) | `identify.py` docstring, board core `usb_serial.cpp` |
| **USB throughput and loss under capture load** | **HW** | Long `rxraw` at the highest packet rate: `usbdrop=0`, `drop=0`; the `micros()` jitter checks H4–H9 |
| Disconnect / reconnect during a session | Done (host, sim); **HW** | Automatic reconnect on the IRX4 re-runs identification (`_open_irx4(reopen=True)`); see 1.6 |

### 1.4 Receive paths (per chip)

Obstacles and upstream sources are tabulated in Grok's `HOPDIAG_ROADMAP_DELTA_AUDIT.md` §4–5 and are not repeated.

| Chip | Done (sim) | HW | Missing |
|---|---|---|---|
| CC2500 | energy survey, trace, sync-matched and `sync none` raw capture | all | fractional-MHz channel plan (`chplan` is fixed at 1 MHz); faster re-arm (duplicates within a dwell) |
| nRF24L01 | `rxraw` with a known sync at 250k / 1M / 2M; XN297 decoding on the host | all | blind discovery at 1M / 2M (2-byte preamble trick; XN297Dump `XN297Dump_RF_init` is the reference); 32-byte FIFO limit |
| A7105 | energy survey; `rxraw` with a known 4-byte ID | all | ID-list probing (mpm-bench / upstream tables). Direct mode is blocked by board routing |
| CYRF6936 | energy survey; DSM bind frames (`preset dsmbind`) | all | SOP / data-code bank probing beyond bind (upstream `CYRF6936_SPI.ino`, mpm-v2 `cyrf6936.c`) |

### 1.5 Independent reception checks

| Item | Status | Evidence / where |
|---|---|---|
| IRX4 emits nothing: single-instrument evidence (required) | Done (source, sim) | `tx=never` identification, receive-only host allowlist, receive guard in `irx4_rx`; labelled "not on-air verified" (`SINGLE_INSTRUMENT_ARCHITECTURE.md` §3) |
| IRX4 emits nothing, checked **on air** by an independent receiver (optional enhancement) | **HW, optional** | Sonoff / MPM-v2 listening while the IRX4 runs `hdng-rx` (Grok §8.1 item 3), only if the operator has one |
| Same transmitter seen by both instruments (channels, timing, payload): optional | Partly Done: comparison code; **HW, optional** | `host/instruments/capture_analysis.py`, clock mapping `clockmap.py`; 18 Dec Sonoff fixtures as references |
| MPM-v2 adapter (receive commands only, transmit refused) | Done (pty, emulator); **HW** through HOPDIAG-NG | `host/instruments/mpmv2_bench_adapter.py`; `docs/hardware/SONOFF_FIRST_SESSION.md` prepared, not run |

### 1.6 Discovery engine and autonomous experiment selection

| Item | Status | Evidence / where |
|---|---|---|
| Blind engine: energy → rate → sync → framing → phases (bind, link, controls), decided within a session from its own results | Done (sim, replay) | `host/passive/engine.py` (`run`, `q_*`) |
| Capability descriptors steering what may be requested | Done | `host/instruments/caps3.py` (IRX4 / MPM-v2, hdng-instrument-caps/3) |
| Follow-up planner: missing properties → receive-only acquisitions or explicit abstention | Done (sim) | `host/hdcoll/followup.py` (hdng-followup-plan/2), lineage replay in `runner.py` |
| Hypothesis layer: naming rule, discriminating next experiment | Done (sim, corpus) | `host/hypotheses/hyp.py` (hypotheses/5); corpus 4 correct / 0 incorrect / 48 abstained |
| Independent acceptance (Grok cfa5d7d, latest run by Codex at `97f4a55`) | Measured | False identifications 0 (pass); abstention 10/10 but over-abstention 2/2 (fail); limitations 4/4 (pass); integrity 2 fixtures (undeclared emulated imports); **discovery 0.447 (fail)**; correct identifications 0/2 (fail) |
| Closed loop across acquisitions | **Done (sim, replay); HW** | `host/hdcoll/autoloop.py` (hdng-autoloop/1). After discovery it plans and runs the receive-only captures that still add information, classifies each as useful / insufficient / failed / instrument-limited, and retries with bounds (longer captures; at most one re-bind retry). It has a hard acquisition budget and journals every choice with its reason. It prompts only for physical states, and a stored re-analysis repeats it exactly. `test_autoloop.py` |
| Per-acquisition quality check in the session | **Done (sim)** | `capture_check.acquisition()` (hdng-acquisition-quality/1, Python extension of the spec's integrity and attribution stages), stored with every capture |
| Disconnect recovery | **Done (sim, injected); HW** | Two automatic reconnects, then an operator prompt (a physical check); bounded retries per request; captures kept |
| GUI: automatic settings, loop progress, live terminal | **Done** | No RF settings on the start form (advanced: capture length, loop on/off, budget); loop card; read-only transcript terminal (`/api/terminal`) |
| Engine gaps owned on the RX side | **Missing** | sync alignment (ACC-04/10), frame reconstruction for varying payloads (ACC-04/05), trivial-address rate discovery (ACC-07), identity-dependent channels (ACC-11). These are what holds discovery at 0.447 |
| Statistical confidence model | Not ours | Grok's specification first; only conservative interim rules on the RX side |

### 1.7 Guided F35 collection workflow (host-controlled)

| Item | Status | Evidence / where |
|---|---|---|
| Operator phases with prompts (startup, bind, rest, each control), immutable captures, collections, export | Done (sim) | `host/hdcoll/runner.py`, `store.py`, GUI `app/` |
| Safety prompts (motors disconnected, receive-only) | Done | GUI and steps |
| **End-to-end F35 session on hardware** (IRX4 `hdng-rx`, then Sonoff) | **HW** | After the stop-gate and the H4–H9 receive checks |
| Re-binding and identity changes handled by the session (startup vs normal) | Partly | Engine phases plus capture-check identity rules; hardware behaviour unverified |

---

## 2. Milestones (in order; each exits only on its criteria)

**M0. Reproducible build: COMPLETE (Codex `973a53a`, image `05b46c39…`, 25,960 B).** Original plan kept below.
- Rebuild `0f71b87` twice with `tools/build_irx4_candidate.py`. Record CLI and core versions, source hashes and image
  hash. Equal hashes, or a documented reason.
- Exit: one recorded image hash for 0.2.1. Nothing is published as a flashing package.

**M1. Stop-gate on the IRX4** (operator approval per step; zero RF). **Prepared:** `docs/hardware/CHECKPOINT_H1_STOPGATE.md`
(exact image and hash, restore images with hashes, steps H1-0 to H1-8).
- Save the current module image first.
- Flash over USB DFU. Check enumeration `1EAF:0004`, the LED pattern and identification `RECEIVE-ONLY`.
- Run the `chip` probe for all four ICs, then restore flight firmware over USB only.
- Exit: Grok §8.2 pass criterion, using the M0 hash.

**M2. Receive checks** (operator; the transmitter is the operator's own, nothing transmits from the instruments)
- The IRX4 emits nothing: the single-instrument evidence above. An on-air check on a Sonoff is an optional enhancement, not an exit criterion (`SINGLE_INSTRUMENT_ARCHITECTURE.md`).
- H4–H9: CC2500 survey and capture, nRF24 capture with a known sync, A7105 read, timestamp jitter, `usbdrop=0`
  under load.
- Optional, only with a supplementary instrument: cross-check against the Sonoff on the same transmitter.
- Exit: every item recorded as passed / failed / limited; no claim beyond what was observed.

**M3. Closed-loop collection: DONE offline (checkpoint below); hardware pending M1/M2.**

| Simulated world (development) | Established link properties (of 9) | Loop captures | Classes | Stop |
|---|---|---|---|---|
| demo250k | 5 → 8 | 2 | useful 3 | every property is established or settled |
| single125k | 5 → 8 | 2 | useful 3 | every property is established or settled |
| packed_dev | 5 → 7 | 5 | useful 3, insufficient 3 | no new information in 2 consecutive rounds |
| dualsync_dev | 6 → 7 | 3 | useful 2, insufficient 2 | no feasible experiment left |
| gfsk250k | 3 → 4 | 4 | useful 2, insufficient 3 | no new information in 2 consecutive rounds |
| xn297_1m | 0 → 0 | 0 | insufficient 1 | no feasible experiment left |
| esb1m | 0 → 0 | 0 | insufficient 1 | no feasible experiment left |
| dsss1m | 0 → 0 | 0 | insufficient 1 | no feasible experiment left |
| spread | 0 → 0 | 0 | insufficient 1 | no feasible experiment left |

Transmitters whose link discovery found gain 1 to 3 properties. Where discovery finds no trustworthy bit rate and sync
word (fast ESB, DSSS, energy-only, XN297 at 1 Mbit/s), the loop makes **no** capture and records why: that gap is M4 /
the receive-path work, not the loop. On the real 18 Dec replay it acquires nothing and changes no finding. Source:
`results/autoloop_20261219/eval.json`.

Original plan:
- Autonomous follow-up mode with a session budget.
- Per-acquisition capture check on `hdng-rx` captures.
- Disconnect handling.
- Exit: in simulation, a session completes F35-like and non-F35 worlds from start to report without operator
  re-launches. Every follow-up and abstention appears in the record.

**M4. Engine gaps** (software)
- The four RX-owned acceptance items (section 1.6).
- Exit: discovery mean in Grok's suite measured again, used only as a regression (the fixtures are disclosed), plus a
  new independent set if Grok provides one.

**M5. Full guided F35 collection on hardware** (operator)
- The IRX4 alone exits this milestone. The same engine on the Sonoff is an optional enhancement.
- Exit: the result reproduces the regression references (section 4) without F35 assumptions in the code. Differences
  are explained or recorded.

**C1. Contributor-ready XN297 aircraft collection** (separate milestone; **not** blocked by M6 or by the four-chip work)
- Status, 19 Dec:
  - guided XN297 collection offline: done (`e0473a8`, test_c1_xn297_collection);
  - module-bay compatibility source: `302edf29`;
  - Windows reproducible build of 0.3.0 (Codex `18c6c974`, `1a718d16…c72c`): **withdrawn**. It hangs on the first
    module-bay byte because the pinned core has no USART2/3 handlers (Grok C1-01, `63b3a36`);
  - 0.3.1 (source `dd3606e`, register-driven USARTs with their own vectors, test_irx4_modulebay): **Windows reproducible
    build complete** (Codex `eb88faa`, `d852e201…0790`, 27,400 bytes; vectors verified in the linked image);
  - SIM-01 real-port survey fix and SIM-02 per-acquisition integrity: done (test_irx4_nonvirtual);
  - physical session: `docs/hardware/C1_OPERATOR_SESSION.md`.
- Acceptance, revised:
  - install from the radio SD card with Flash ext. Multi (EdgeTX 2.11.4);
  - HOPDIAG-NG over the module USB port;
  - a complete guided collection;
  - restore of normal MultiProtocol from the radio menu;
  - no unintended RF.
- Scope: a guided, host-controlled collection of XN297-family toy aircraft (SAYZON / Park10 class) by a non-technical
  contributor, ending in one export. It uses only the parts it needs: the guided steps and readiness, the autonomous
  loop (M3) and the capture-quality checks. Instrument: the IRX4 with `hdng-rx` on the nRF24 at known-format XN297
  settings, or the Sonoff.
- Depends on: H1 and the nRF24 part of M2 (USB, recovery, known-format nRF24/XN297 reception measured), and the R1 integrity
  and loss counters (RX-05) so a bad capture is caught on facts. It does not depend on CC2500 trim, A7105, CYRF or blind
  1M/2M discovery.
- Until then, the legacy XN297Dump recorder (frozen, spec 2.1.0) remains a collection option. Today's physical
  recorder session is to be preserved as a frozen regression reference when its files are added.
- Exit: a non-technical contributor completes the session without help on an XN297 aircraft other than the F35. The
  P-51 stays the independent case.

**M6. Receive-path extensions** (software, then HW). Reconciled with Grok's four-chip audit (`7ebdc49`) in
`docs/RX_REUSE_RECONCILIATION.md`: four confirmed defects (RX-03, RX-04, RX-05, RX-15), upstream-backed improvements,
experimental capabilities, hardware limits, and batches H0 / R1 / R2 / R3. Firmware stays frozen until H1 passes.
- Fractional channel plan, nRF24 blind 1M/2M, A7105 ID probing, CYRF SOP probing.
- Reuse the upstream sources Grok tabulated in §5; only once M2 shows the base paths work.

The P-51 remains an independent evaluation case (`docs/contributors/P51_PREREGISTRATION.json`). It is collected
whichever pathway is available, and nothing above depends on it.

## 3. Reuse map

| Need | Reused from | Status |
|---|---|---|
| USB output on the IRX4 | HOPDIAG 3.4.1 ring (`SGF22_nrf24l01.ino`, F35_HOPDIAG_USB) | ported |
| USB build option, bootloader layout | HOPDIAG `mkdiag_usb.sh` → board `debug_option=native`; Codex `tools/build_irx4_candidate.py` | in use |
| Host serial plumbing | HOPDIAG-NG `link.py` / `identify.py` (same port settings as HOPDIAG `hdlab.py`) | in use |
| Receive register sequences | upstream MULTI drivers; mpm-bench presets (DSM bind ported); mpm-v2 `cc2500.c` / `a7105.c` / `cyrf6936.c` | per Grok §5 |
| Second instrument | mpm-v2 bench firmware unmodified + `mpmv2_bench_adapter.py` | in use |
| Capture quality rules | capture-check spec 2.1.0 (Python reference) | to wire into sessions (M3) |

## 4. Regression references (not assumptions)

- Historical corpus and payload replay: `corpus/REAL_CAPTURE_MANIFEST.json`, `corpus/PAYLOAD_REPLAY.json`.
- 18 Dec Sonoff captures: `tests/fixtures/sonoff_f35_stock_*`.
- October XN297Dump archive and the SGF22-family dumps (research census).
- The capture-check golden vectors.
- **To add:** the 19 Dec physical XN297Dump recorder session (files and notes), with SHA-256, as a frozen reference.

The engine may be tested against these. It may not contain their values (addresses, channels, periods) as constants.

## 5. Not repeated (completed elsewhere)

- Grok: `HOPDIAG_RX_FIRMWARE_COMPATIBILITY_INVESTIGATION.md` (do_version, metadata, recovery, stop-gate);
  `HOPDIAG_ROADMAP_DELTA_AUDIT.md` (P0–P2, four-chip obstacles, upstream implementations); confidence-math review;
  the independent acceptance suite `cfa5d7d`.
- Codex: `results/irx4_build_b51f266/HANDOFF.md` (compile check, linkage finding, XN297Dump artifact); TX offline API
  and protocol-spec schema (parked).
- Claude: `docs/upstream/MPM_BENCH_REUSE.md`, `docs/upstream/FIRMWARE_PATHWAYS_INVENTORY.md` (component inventory),
  `docs/contributors/CAPTURE_CHECK_SPEC.md`.
