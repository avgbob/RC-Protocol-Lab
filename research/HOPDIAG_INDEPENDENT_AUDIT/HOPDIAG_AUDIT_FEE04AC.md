# Independent Engineering Audit of HOPDIAG-NG at `fee04ac` (`0.3.1-candidate`)

**Audit Date:** 2026-12-19  
**Role:** Independent technical verification (read-only audit; no repository files modified, no firmware written or flashed, no RF transmitted)  
**Primary Targets:**
- `avgbob/RC-Protocol-Lab` branch `research/hopdiag-ng-irx4-beta` at `fee04ac` (`0.3.1-candidate`, 4 commits past `6d128e8`)
- `avgbob/RC-Protocol-Lab` branch `codex/hopdiag-corpus` at `3ad89dc` (3 commits past `6d128e8`, unmerged)
- Attached release archive `hopdiag-ng-collections-0.3.1-candidate.zip` (`SHA-256: a666e54a1156842ba521ecbe54adf0bcd2be0ae204ecbbc9be55d36c9c697633`)
- Prior audited MPM-v2 archive (`raphaelcoeffic/mpmv2` at `cb6da60883eed6183e11b6d31d16efda0027a960`, 965/965 upstream files byte-for-byte identical + `tools/bench/mpm_bench_capture.py` + 5 unindexed raw ZBDongle-P captures)
- `avgbob/DIY-Multiprotocol-TX-Module` and `pascallanger/DIY-Multiprotocol-TX-Module` (`a4c78ca`)
- Preserved historical baseline: `research/hopdiag-independent-audit` at `f642a182` (`6d128e8` audit + Addendum A)

---

## 1. Executive Verdict

**Verdict: NOT READY for hardware beta release; SUBSTANTIAL engineering progress on software integration, hypothesis hygiene, and corpus reconciliation since `6d128e8`.**

Between `6d128e8` (`0.3.0-candidate`) and `fee04ac` (`0.3.1-candidate`), the project resolved three of the top software blockers from the baseline audit:
1. **Optional MPM-v2 bench integration** (`3bdb73b`, `fee04ac`): genuinely reuses the existing `mpmv2_bench_adapter.py`, `LiveInstrument`, unmodified `mpm_bench.py`, and `sim/bench_emulator.py` (verified live: `test_mpmv2_session.py` passes 12/12 checks in 146 s).
2. **Hypothesis & unknown-protocol discipline** (`62bcc31`): upgrades to `hdng-hypotheses/2` and `hdng-next-experiment/2`, making `UNKNOWN (not in the database)` an explicit always-open alternative, enforcing a two-support/one-distinctive naming rule, and fixing simulator identity spoofing (`fw=none sim=hdrx-pysim`).
3. **Corpus archive reconciliation** (`codex/hopdiag-corpus` @ `3ad89dc`): opens the previously unopened Oct 2–3 recovery archive (verifying all 38 member hashes, indexing 31 new payload fixtures and 1 exact alias), fixes stop-only transcript classification (`RX_BEACON_FINAL_STOP.log.gz`), and freezes 51 unique dumps / 143,307 records into `PAYLOAD_REPLAY.json`.

**Why `fee04ac` is still blocked from calling itself a working beta:**
- **Zero hardware validation on the IRX4 receive-only path** (`firmware/irx4_rx` remains simulation-only) and **zero hardware validation of the collections app's MPM-v2 session path** (only the PTY emulator was tested).
- **Newly introduced serial-handle leak in `Runner.run()`** (`hopdiag-ng/host/hdcoll/runner.py:378-383`): `_open_mpmv2()` assigns `self._bench` and opens a transcript file handle, but `finally:` only closes `self.link`, leaking the serial port handle on every MPM-v2 session.
- **Unmerged parallel workstreams**: `codex/hopdiag-corpus` (`3ad89dc`) is branched off `6d128e8` and has not been merged with `fee04ac`, and its `test_import_real_dumps.py` assertions will diverge under `hypotheses/2`.
- **Unresolved structural gaps within the existing architecture**: capability descriptors remain split across two incompatible schemas (`hdng-instrument-caps/1` vs `hdng-instrument-capabilities/2`), `host/imports/flow.py` still runs a separate miniature blind analyzer (`hdng-import-blind/1`) instead of `passive/engine.py` + `blindrf/`, and `hyp.py:next_experiment()` has concrete bucketing/weighting flaws.

No architecture redesign is needed: every remaining software defect can be resolved cleanly inside the existing collection/adapter/engine architecture.

---

## 2. Inventory of Accessible Commits & Attached Artifacts

### 2.1 Git Repositories & Relevant Branches (Verified Read-Only)

| Repository | Branch | HEAD Commit | Role / Notes |
|---|---|---|---|
| `avgbob/RC-Protocol-Lab` | `main` | `547b668` | Upstream mod-4 census, `hopdiag/3.4.1/`, XN297Dump AUTO fix validation (#1233) |
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-ng-irx4-beta` | `fee04ac` | **HOPDIAG-NG `0.3.1-candidate`** (4 commits past `6d128e8`) |
| `avgbob/RC-Protocol-Lab` | `codex/hopdiag-corpus` | `3ad89dc` | **Codex corpus reconciliation & payload replay** (3 commits past `6d128e8`, unmerged) |
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-independent-audit` | `f642a18` | Published docs-only `6d128e8` baseline audit + proposed v3 schemas |
| `avgbob/RC-Protocol-Lab` | `research/engineering-handoff-package` | `370a175` | Standalone handoff package + `codec/reference_codec.py` |
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-protocol-fingerprint-db` | `f8b09b2` | Fingerprint DB source (vendored into `hopdiag-ng` at `7523828`, zero DB drift) |
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-deterministic-discovery` | `404a7ff` | Earlier deterministic discovery engine |
| `avgbob/DIY-Multiprotocol-TX-Module` | `master` | `39254e5` | Main fork branch |
| `avgbob/DIY-Multiprotocol-TX-Module` | `experimental/kf8xx` | `acdf279` | `KF8XX_nrf24l01.ino` (462 lines) + RF transport corrections |
| `avgbob/DIY-Multiprotocol-TX-Module` | `xn297dump-auto-fixes` | `0a44b6f` | Upstreamed XN297Dump AUTO fixes |
| `pascallanger/DIY-Multiprotocol-TX-Module` | `master` | `a4c78ca` | Upstream master (includes PR #1235) |
| `raphaelcoeffic/mpmv2` (pinned archive) | `main` | `cb6da608` | Pinned ZBDongle-P bench firmware & `tools/bench/mpm_bench.py` |

### 2.2 Commit Delta Since Baseline (`6d128e8`)

**On `research/hopdiag-ng-irx4-beta` (`6d128e8..fee04ac`, 22 files changed, +3508 / -111):**
- `62bcc31`: `hdng-hypotheses/2` & `hdng-next-experiment/2`, explicit `UNKNOWN (not in the database)`, two-support/one-distinctive naming rule, simulator identity fix (`fw=none sim=hdrx-pysim`), `S06_demo250k_result_SIMULATED.json` fixture & `test_hypotheses.py`.
- `3bdb73b`: Optional per-session MPM-v2 bench integration in `runner.py`, `derive.py`, `hdng_app.py`, `ui.html`; `CAPTURE_RECORD_FORMAT.md`; `MULTIPROTOCOL_REUSE_AUDIT.md`.
- `5889df1`: Firmware-sim identity test update; `test_app_gui.py` exercises missing-`MPMV2_DIR` refusal.
- `fee04ac`: `test_mpmv2_session.py` switched to `sim/bench_emulator.py` (which now reports `emulator=bench_emulator simulated=1`); duplicate emulator removed.

**On `codex/hopdiag-corpus` (`6d128e8..3ad89dc`, 11 files changed, +111544 / -3574):**
- `8806a59`: Real capture inventory + frozen `PAYLOAD_REPLAY.json` (`observed-payload-replay/1`) + `build_payload_replay.py` + `test_payload_replay.py`.
- `f426d62`: Recovered Dec 13 capture head + enhanced scanner / archive parsing in `host/imports/formats.py`.
- `3ad89dc`: Reconciled all 38 members of `SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip` + classified `RX_BEACON_FINAL_STOP.log.gz` as stop-only control transcript.

### 2.3 Attached `0.3.1-candidate` Release Archive Verification

- **Checksum file (`.txt`):** `a666e54a1156842ba521ecbe54adf0bcd2be0ae204ecbbc9be55d36c9c697633  hopdiag-ng-collections-0.3.1-candidate.zip`
- **Actual ZIP SHA-256:** `a666e54a1156842ba521ecbe54adf0bcd2be0ae204ecbbc9be55d36c9c697633` (**exact match**).
- **Internal manifest (`SHA256SUMS.txt`):** 180/180 entries verified `OK`.
- **Diff against `fee04ac:hopdiag-ng/`:** **0 differing common files**. The ZIP is a clean, stripped release bundle built directly from `fee04ac` (adds `LICENSE` and `SHA256SUMS.txt`; omits dev-only tests, `docs/ARCHITECTURE.md`, `STATUS.md`, `handoff/`, `profiles/`, `schema/`, `instruments/`, and historical research fixtures).

---

## 3. Delta Assessment (`6d128e8` → `fee04ac` + `codex/hopdiag-corpus`)

### 3.1 Findings Resolved Since `6d128e8`
1. **MPM-v2 / Sonoff bench wired into `hdcoll/runner.py` and `app/hdng_app.py` (`3bdb73b`, `fee04ac`):** Users can select MPM-v2 per session in the GUI wizard, view capabilities/limits prior to capture, and run the passive engine through `mpmv2_bench_adapter.py` + `LiveInstrument` with fail-closed missing-checkout refusal and zero silent fallback to IRX4.
2. **Duplicate bench emulator removed (`fee04ac`):** `test_mpmv2_session.py` now runs over the existing `sim/bench_emulator.py`, which explicitly tags `emulator=bench_emulator simulated=1` so emulated bench sessions are stamped `SIMULATED`, never `LIVE-UNVALIDATED`.
3. **Simulator identity spoofing fixed (`62bcc31`, `5889df1`):** `pysim.py` now reports `fw=none sim=hdrx-pysim model=0.3.1 models-fw=0.2.0-candidate`, and `runner.py:_open_irx4()` (L269-270) explicitly refuses any serial device claiming `sim` or `fw=none`.
4. **Explicit `UNKNOWN (not in the database)` hypothesis & naming gate (`62bcc31`):** `hyp.py` (`hdng-hypotheses/2`) keeps `UNKNOWN` permanently open, requires ≥ 2 supporting features including ≥ 1 distinctive feature to name a protocol, and runs experiment selection against `UNKNOWN` even when only 1 candidate remains.
5. **MultiProtocol tool host-control boundary documented (`3bdb73b`):** `docs/beta/MULTIPROTOCOL_REUSE_AUDIT.md` explicitly documents that `XN297Dump` and `Scanner` are radio-menu tools, not live HOPDIAG-NG backends.
6. **Recovery ZIP and stop-only transcript resolved on `codex/hopdiag-corpus` (`3ad89dc`):** All 38 members of `SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip` are hashed and indexed (31 new payload fixtures, 1 exact alias, 6 non-payload members), and `RX_BEACON_FINAL_STOP.log.gz` is properly classified as a 0-acquisition stop-only transcript.

### 3.2 Findings Still Outstanding
1. **Zero IRX4 hardware validation** (`firmware/irx4_rx/bin/` remains `UNTESTED` on STM32F103 + 4-in-1 silicon; polling jitter, CC2500 CS threshold, A7105 3-wire SPI, and nRF24 CE-high RX remain unmeasured).
2. **Zero hardware validation of the collections app's MPM-v2 session path** (only the PTY emulator was tested; live ZBDongle-P hardware has not been exercised through `hdng_app.py` / `runner.py`).
3. **Capability descriptors remain un-unified:** `mpmv2-bench-zbdongle-p.json` is still `hdng-instrument-caps/1` while `irx4-plus-hdng-rx.json` is `hdng-instrument-capabilities/2`, and `hdng_app.py:instruments()` / `derive.py:FEASIBLE` hardcode capability summaries in Python instead of reading a single contract.
4. **Split blind analysis engines:** `host/imports/flow.py` (`hdng-import-blind/1`) still implements its own miniature byte-role and 1-byte checksum detector rather than routing through `host/passive/engine.py` + `host/blindrf/`.
5. **`MPMV2_DIR` hard-crash in legacy tests:** `test_mpmv2_pty.py` (L14) and `test_mpm_bench_capture.py` (L58) still raise `KeyError: 'MPMV2_DIR'` when unset, and `test_xn297_py.py` exits `RC=1` without `MPMV2_DIR`.
6. **Held-out engine defects `H3` (500k single-channel steering attribution) and `H4` (dual-sync post-bind re-acquisition)** remain open and unchanged since `0.1.0`.
7. **Unindexed raw ZBDongle-P captures from the MPM-v2 archive:** The 5 brand-new raw hardware logs (~49,659 frames: `REARM_CALIBRATION.log`, `FRESH_BIND_VALIDATION.log`, `HOP_CHANNEL_VALIDATION (1).log`, `KF8XX_MPM_REDUCED_CH50_BIND.log`, `KF8XX_STOCK_CH52_INIT.log`) and the full uncropped `HOP_CHANNEL_VALIDATION.log` (24,273 frames) are still not incorporated into `REAL_CAPTURE_MANIFEST.json`.
8. **Stale documentation & inline strings:** `STATUS.md` still says `0.2.0-candidate` ("IRX4 Plus as the only capture instrument"), `docs/ARCHITECTURE.md` is still Phase 1, `docs/MPMV2_SONOFF_AUDIT.md` still says "desk audit only, no hardware touched", and `host/hdcoll/derive.py:135,139` still says `(planned; not in this beta)` for XN297 1M preamble capture even though `extra_stages.py` implemented it in `0.2.0`.

### 3.3 Newly Introduced Defects or Architectural Drift
1. **Serial port & transcript file leak on MPM-v2 sessions (RELEASE-BLOCKING):** In `host/hdcoll/runner.py:286-288`, `_open_mpmv2()` opens a transcript file handle `tf` and creates `self._bench = AD.Mpmv2Bench(...)`, but `Runner.run()`'s `finally:` block (L378-383) only calls `self.link.close()`. On every MPM-v2 session, `self._bench` (holding the serial port) and `tf` are never closed—blocking subsequent sessions on the same serial port (especially on Windows).
2. **Misleading `_chip_stages()` return value:** `runner.py:331-335` documents `_chip_stages()` as *"only for IRX4 / simulated IRX4 sessions"*, yet returns `True` for `mpmv2` and `replay` (currently masked only because L350 separately guards `if self.mode in ("irx4", "sim", "stored")`).
3. **Emulated MPM-v2 capture-record label drift:** `Recording.acquire()` (`runner.py:117-120`) writes `instrument_name = INSTRUMENT_NAMES.get(r.mode, r.mode)` = `"MPM-v2 bench (Sonoff ZBDongle-P)"` on every capture record even when `identity["simulated"]` is `True` (where `identity["instrument"]` is `"MPM-v2 bench EMULATOR"`).
4. **No disconnect recovery for MPM-v2:** `runner.py:240` (`recover()`) hard-returns `False` whenever `self.mode != "irx4"`, so an MPM-v2 USB hiccup aborts the session instead of offering reconnect/resume.
5. **Mathematical defects in `hdng-next-experiment/2` (`62bcc31`):** Disjoint `json.dumps` bucketing contradicts `_compare()` tolerance windows; unnormalized `tot` when `unknown` candidates exist; silent `[:12]` candidate truncation when `not named` (detailed in Section 4.8).
6. **Hardcoded `FEASIBLE["mpmv2"]` in `derive.py:207-215`:** Duplicates capability knowledge outside JSON descriptors and marks all 5 experiments feasible for both IRX4 and MPM-v2 without encoding rate/sync-length differences (e.g., MPM-v2 can run blind 1M/2M `rxraw` with 1–4 B sync; IRX4 CC2500 cannot).

### 3.4 Existing Components That Remain Underutilized
- **`host/instruments/clockmap.py`**: Piecewise linear/drift clock-mapping module exists and is tested, yet is not wired into `hdcoll/runner.py` or `derive.py` to normalize device-microsecond vs host-monotonic timestamps across IRX4 and MPM-v2.
- **`host/mpmv2_tools/mpm_bench_capture.py`**: Proven, standalone capture recorder (byte-for-byte identical to the pinned MPM-v2 archive's `tools/bench/mpm_bench_capture.py`), but not integrated as a raw-log exporter or import round-trip verifier inside `hdcoll/`.
- **`host/encoding/` (`primitives.py`, `profile.py`, `verify_ota.py`)**: Well-structured generic profile-to-air-bytes encoder and OTA receive checker already in `hopdiag-ng`, ready to anchor Codex's discovery-to-encoder bridge, but currently disconnected from `hdcoll/` outputs.
- **`host/blindrf/` and `host/passive/byte_roles.py`**: Full blind framing/FEC/whitening/CRC16/byte-role analyzers are unused by `host/imports/flow.py`.
- **`hopdiag/3.4.1/tools/hopdiag_build/mkdiag_usb.sh`**: Proven native-USB STM32F103 build flags and non-blocking ring-buffer pattern on `main`, not yet cross-checked against `firmware/irx4_rx/build_irx4_rx.sh`.

### 3.5 Compatibility Concerns: Claude's RX (`fee04ac`) vs Codex's TX / Corpus Work
1. **Unmerged branch divergence & test breakage:** `codex/hopdiag-corpus` (`3ad89dc`) branched from `6d128e8` and modifies `host/tests/test_import_real_dumps.py` (L40–120), while `fee04ac` modifies L128–152 of the same file. While git can textually auto-merge those non-overlapping hunks, **the merged test will fail semantically** unless updated: under `6d128e8` (`codex/hopdiag-corpus`), the ambiguous dump yields 25 leading candidates (`['Bayang', 'BugMini', 'CG023', 'CX10', ...]`), whereas under `fee04ac` (`hypotheses/2`), the naming rule narrows it to 3 candidates (`['KAMTOM', 'OMP', 'V911S']`) and changes the selected experiment from `payload_bytes` to `packet_period_us`.
2. **Schema disconnect between `observed-payload-replay/1` and `hdcoll`:** Codex's `PAYLOAD_REPLAY.json` uses `format: "observed-payload-replay/1"` with fixture/arrival-scenario records, whereas `hdcoll` expects either raw dump files via `imports/flow.py` or `ReplayInstrument` directories (`tests/acceptance_corpus/*`). A thin loader adapter is needed so `hdcoll` can replay Codex's 51 frozen dumps directly.
3. **RX-to-TX handoff schema alignment:** Claude's `host/encoding/profile.py` and `handoff/two_motor_toy_aircraft_20261218/` represent a protocol as a declarative JSON profile + `primitives.py` transforms, whereas Codex's `experimental/kf8xx` (`KF8XX_nrf24l01.ino`) and `research/ENGINEERING_HANDOFF_PACKAGE/codec/reference_codec.py` encode framing/FEC/timing directly in C++/Python. Without a shared frozen intermediate spec (e.g., `hdng-protocol-spec/1` emitted only *after* blind freeze), RX findings cannot automatically generate TX test vectors for `verify_ota.py` or firmware encoders.
4. **Provenance vocabulary mismatch:** `hdcoll` (`fee04ac`) uses `SIMULATED` / `RECORDED` / `LIVE-UNVALIDATED` / `UNKNOWN`, while `caps/1` uses `ours-hardware-verified` / `upstream-measured` / `unverified`, `capabilities/2` uses `datasheet` / `source` / `simulated` / `hardware`, and `hdng-session/1` uses `LIVE-VALIDATED` vs `HARDWARE-VALIDATED`.

### 3.6 Critical-Path Blockers for Actual Hardware Operation
1. **Fix MPM-v2 serial-port & transcript leak in `runner.py`** (cannot reliably run >1 live MPM-v2 session without releasing the port).
2. **Execute live ZBDongle-P hardware smoke test through `hdng_app.py` / `runner.py`** (lowest-risk path to the first `HARDWARE-VALIDATED` collection session using already-proven bench firmware).
3. **Execute `docs/beta/HARDWARE_VALIDATION_CHECKLIST.md` on physical IRX4 Plus** (verify native USB enumeration, all 4 chip probes, TX-guard non-emission on spectrum/sniffer, CC2500 CS threshold calibration, A7105 3-wire SPI readback, nRF24 CE-high RX, and polling-loop timestamp jitter).
4. **Reconcile and merge `codex/hopdiag-corpus` (`3ad89dc`) with `fee04ac`** so the expanded 51-dump corpus and enhanced parser run under `hypotheses/2`.

---

## 4. Detailed Verification of All 10 Focus Areas

### Area 1: MPM-v2 Integration Reuse at `fee04ac`
- **Verified genuine reuse:** `host/hdcoll/runner.py:_open_mpmv2()` (L275–301) imports and calls `host/instruments/mpmv2_bench_adapter.py:open_bench()` and `Mpmv2Bench`, wraps it in `host/passive/instruments.py:LiveInstrument`, and loads `host/instruments/caps/mpmv2-bench-zbdongle-p.json` (pinned to `cb6da60883eed6183e11b6d31d16efda0027a960`). No protocol logic or serial framing was duplicated.
- **Emulator reuse (`fee04ac`):** `host/tests/test_mpmv2_session.py` runs end-to-end against `sim/bench_emulator.py` (which identifies itself via `emulator=bench_emulator simulated=1`) and `sim/synthetic_tx.py:gfsk250k()`. **Live test result:** `PASS` (12/12 checks, 44 capture records, 300 receive-only commands, 146 s, `FAILURES: 0`).
- **Missing-checkout handling:**
  - `app/hdng_app.py:start_session()` (L259–266) and `runner.py:_open_mpmv2()` (L279–281) cleanly refuse MPM-v2 sessions when `MPMV2_DIR` is unset or missing `tools/bench/mpm_bench.py`, with zero fallback to IRX4.
  - `test_mpmv2_session.py` skips cleanly (`SKIPPED: needs MPMV2_DIR`, `RC=0`) when unset.
  - **Remaining fragility:** `test_mpmv2_pty.py` (L14) and `test_mpm_bench_capture.py` (L58) still crash with `KeyError: 'MPMV2_DIR'`, and `test_xn297_py.py` exits `RC=1` when `MPMV2_DIR` is unset. All three pass when `MPMV2_DIR` points to the pinned `cb6da608` checkout.
- **Defects found in `runner.py`:**
  - `self._bench` and transcript handle `tf` are never closed in `Runner.run()` `finally:` (L378–383).
  - `recover()` (L240) ignores `mode == "mpmv2"`.
  - `_chip_stages()` (L331–335) returns `True` for `mpmv2` (masked by L350).

### Area 2: Instrument Capability & Capture-Record Contract Unification
- **Capability descriptors are NOT unified:**
  - `host/instruments/caps/mpmv2-bench-zbdongle-p.json` remains `hdng-instrument-caps/1` (array of capability objects, `tx_policy: "authorised-run-only"`, `clock` object).
  - `host/irx4/caps/irx4-plus-hdng-rx.json` remains `hdng-instrument-capabilities/2` (per-chip dict `nrf24/cc2500/a7105/cyrf`, `tx_policy: "never"`, `hardware_validated: false`).
  - `app/hdng_app.py:instruments()` (L227–240) and `host/hdcoll/derive.py:FEASIBLE` (L207–215) bypass both schemas with hardcoded Python dicts/strings.
- **Capture-record contract (`docs/beta/CAPTURE_RECORD_FORMAT.md`):**
  - `Recording.acquire()` (`runner.py:115–121`) stamps `request`, `phase`, `instrument`, `instrument_kind`, `instrument_name`, and `provenance` on every immutable capture record.
  - **Gaps:** (a) `instrument_name` stays `"MPM-v2 bench (Sonoff ZBDongle-P)"` even for emulated MPM-v2 sessions; (b) `replay` sets `self.identity = {"replay": ...}` without `provenance` or `instrument`; (c) clock-domain metadata (`clock_source`, `unit_us`, `reset_marker`, `host_monotonic_ns`) is not yet propagated onto capture records.

### Area 3: Analytical Pipeline Parity (Imported vs Live vs Simulation)
- **Live (IRX4 & MPM-v2) and Simulation (`sim`) & Replay (`replay`)** all execute `host/passive/engine.py:Engine.run()` + `host/blindrf/`, with IRX4/`sim` additionally running `extra_stages.py` (XN297 1M preamble capture, A7105 cross-check).
- **Imported recordings (`host/imports/flow.py`) do NOT use the same analytical pipeline:**
  - `flow.py` implements a separate miniature analyzer (`ENGINE = "hdng-import-blind/1"`, L28–115) with its own `_roles()` (4 coarse classes, missing `byte_roles.py`'s dominant-with-episodic/sporadic detection) and `_check()` (only 1-byte tail `sum8`/`xor8`/8×`crc8`, missing 16-bit CRC, FEC, and whitening).
  - **Parity that DOES hold:** Both paths freeze `result.json` + `result.sha256` via `derive.finish()` before `hyp.py` runs, and `flow.py` strictly quarantines filenames and user tags into `untrusted_labels.json` until after the freeze (verified live by `test_import_real_dumps.py`: 4 differently named/labelled imports of identical bytes produce bit-identical blind results).

### Area 4: HOPDIAG 3.4.1 Firmware & USB Infrastructure Reuse for IRX4
Inspected `hopdiag/3.4.1/` on `origin/main` (`547b668`):
- **High-value reusable patterns:**
  1. **Native USB CDC build & non-blocking logging (`tools/hopdiag_build/mkdiag_usb.sh`):** Proves `-DSERIAL_USB -DARDUINO_MULTI_DEBUG` on STM32F103CB with the exact IRX4 Plus 20 KB bootloader linker script (`bootloader_20.ld`), silences blocking framework `debug(...)` macros, and routes output through a non-blocking ring buffer. Directly applicable to harden `firmware/irx4_rx/irx4_rx.ino:hal_write()` (which currently calls `Serial.write()` directly and can stall polling if USB host buffers fill).
  2. **Board pinout & antenna switch (`Pins.h` / `rf_switch`):** Already reused in `irx4_rx.ino` (`PE1=PB4`, `PE2=PB5`, `CC25_CSN=PB6`, `NRF_CSN=PB7`, `CYRF_RST=PB8`, `A7105_CSN=PB9`, `CYRF_CSN=PB12`).
  3. **Host-side serial session discipline (`docs/F35_HOPDIAG/HOST_CONTROL.md`, `tools/hopdiag_host/hdconsole.py`):** Proven native-USB host command/log framing over STM32F103 on physical IRX4 Plus hardware (operator runs, Dec 17 2026).
- **MUST NOT be carried over into `irx4_rx`:**
  - `F35_hopdiag_core.h` active TX state machine, `SGF22_nrf24l01.ino`, `XN297_EMU.ino` TX paths, PA-enable GPIO transitions, and any dependency on radio-bay PPM/serial channels or throttle-stick interlocks (`irx4_rx` must remain strictly receive-only with compile-time and runtime TX register/strobe guards).

### Area 5: Discovery-to-Encoder Bridge Feasibility
- **Existing reusable building blocks:**
  - `hopdiag-ng/host/encoding/primitives.py`, `profile.py`, `verify_ota.py` (all 3 tests `test_encoding_vectors.py`, `test_tx_profile.py`, `test_verify_ota.py` **PASS live** at `fee04ac`, `FAILURES: 0`). `profile.py` converts declarative JSON profiles into timed `(time, channel, on_air_bytes)` schedules with a built-in throttle-rest interlock and zero radio I/O.
  - `hopdiag-ng/handoff/two_motor_toy_aircraft_20261218/codec.py` and `research/ENGINEERING_HANDOFF_PACKAGE/codec/reference_codec.py` (`370a175`): zero-dependency host reference codecs (e.g., 15 B plaintext → Rate-1/2 K=3 FEC → 4×4 interleaver → bit-reversed CC2500 PN9 → 30 B air frame).
  - `avgbob/DIY-Multiprotocol-TX-Module` branch `experimental/kf8xx` (`acdf279`, `Multiprotocol/KF8XX_nrf24l01.ino`): concrete target firmware encoder pattern.
- **Assessment:** The existing infrastructure cleanly supports Codex's discovery-to-encoder bridge **provided one strict boundary is enforced**:
  `Blind Capture → Frozen result.json (SHA-256) → Post-Freeze Spec Export (hdng-protocol-spec/1) → profile.py / reference_codec.py → Offline Simulator & verify_ota.py Receive Check → Authorized Firmware Encoder`.
  This keeps TX encoding completely downstream of the blind freeze, prevents label leakage back into discovery, and preserves `irx4_rx`'s receive-only guarantee.

### Area 6: Established Open-Source RF Discovery Techniques for Hardware Limitations
1. **nRF24L01+ Promiscuous 2-Byte Preamble Sniffing (Travis Goodspeed / Bastille `MouseJack` / `nrf24-sniffer`):** Setting `SETUP_AW = 0x00` (undocumented 2-byte address) with `RX_ADDR_P0 = 0x0055` or `0x00AA`, `EN_AA = 0`, `EN_CRC = 0`, `RX_PW_P0 = 32` turns an nRF24L01+ into a 1M/2M promiscuous preamble sniffer. **Status in `hdrx.c:134`:** Already coded as an experimental path (`sync_bits == 16`), currently off by default and unvalidated on IRX4 silicon (some BK2421/Si24R1 clones differ from genuine Nordic nRF24L01+ on `SETUP_AW=0`).
2. **CC2500 Asynchronous Serial / Carrier-Sense Gated Raw Capture:** `hdrx.c:cc_cfg()` already uses carrier-sense gated FIFO capture (`≤ 500 kbit/s`) + host-side correlation. True asynchronous transparent mode (`PKTCTRL0.PKT_FORMAT = 3`) requires routing `GDO0`/`GDO2` to an MCU timer/SPI input, which is blocked if the IRX4 board does not route CC2500 GDO pins to STM32 GPIOs (schematic verification required).
3. **A7105 Raw / Direct Mode vs FIFO Mode:** As `BETA_STATUS.md` notes from `Pins.h` and `A7105_SPI.ino`, both A7105 GIO pins drive the RF front-end TX/RX switch on the IRX4 Plus, blocking direct-mode demodulator streaming. Only FIFO mode with a known 32-bit ID (`A7105_WriteID`) is viable on this PCB.
4. **Offline Bitstream & Statistical Framing Tools (`URH`, `inspectrum`, `rfcat`):** Useful as *offline* reference/import formats for IQ or demodulated bitstreams when an operator has an SDR alongside IRX4/Sonoff; not needed inside the embedded firmware.

### Area 7: Chip-Specific Acquisition Improvements (`firmware/irx4_rx/hdrx.c`)
- **CYRF6936 (`hdrx.c:324-334`):** Currently **energy-survey only** (`if (packets) return "unsupported cyrf6936 capture needs the transmitter's DSSS codes"`).
  - *Documented improvement path:* Upstream `CYRF6936_SPI.ino` (`a4c78ca`, L192–253) and DeviationTX implement `CYRF_ConfigSOPCode()`, `CYRF_ConfigDataCode()`, and `CYRF_FindBestChannels()`. While blind arbitrary-DSSS recovery is infeasible on a CYRF6936, **known-family SOP/DATA_CODE dictionary probing** (e.g., DSM2/DSMX, Devo, J6Pro, Walkera, Traxxas public SOP tables from `CYRF6936_SPI.ino` / `DSM_cyrf6936.ino`, gated by RSSI peak channels) can be added as an optional *post-survey chip-family stage* analogous to the existing XN297 `71 0F 55` stage—without breaking blind discovery discipline.
- **nRF24L01 / XN297 (`hdrx.c:124-176`):**
  - Currently supports 24/32/40-bit sync at 250k/1M/2M (plus experimental 16-bit `SETUP_AW=0`), max 32 B, RPD-only level, polling `micros()` timestamp.
  - *Concrete improvements:* (a) Hardware-validate `SETUP_AW=0` on the IRX4's actual nRF24/clone silicon with `0xAA55`/`0x55AA` preambles across 250k/1M/2M; (b) pair raw 32 B captures with `host/xn297probe/xn297_py.py` blind bit-shift + descramble + CRC16 sweep (matching `XN297Dump_nrf24l01.ino` AUTO's 3/4/5-byte address length search); (c) note `CE` is tied high on IRX4, so `hdrx.c:130`'s `CONFIG=0x00` → `0x03` transitions + 1.7 ms settle must be verified on hardware for FIFO flush races.
- **A7105 (`hdrx.c:265-321`, `irx4_rx.ino:39-57`):**
  - Uses hardcoded FLYSKY register table (`a7105_regs[]`), `500000/n` rates, 32-bit ID required, uncalibrated `0x1D` RSSI, and manual 3-wire SPI bit-bang/BIDIMODE switching in `hal_spi_read3w()`.
  - *Concrete improvements:* (a) Hardware-verify `hal_spi_read3w()` BIDIMODE toggle (STM32F103 SPI2 `SPE` disable/enable timing is notoriously sensitive to extra clock pulses); (b) verify IF/VCO calibration status bits (`reg 0x02` bits 0–2, `reg 0x22`/`0x25` FBCF/VBCF failure flags, not just timeout) as done in `A7105_SPI.ino`; (c) support Hubsan/AFHDS2A register presets alongside FLYSKY when probing known 32-bit IDs.

### Area 8: Mathematical Justification of Protocol Matching (`host/hypotheses/hyp.py`)
`hdng-hypotheses/2` (`62bcc31`) is a major improvement over `6d128e8` (verified live: `test_hypotheses.py` passes 19/19 checks, `FAILURES: 0`). However, four concrete mathematical flaws remain:
1. **Disjoint `json.dumps` bucketing contradicts `_compare()` tolerances (`hyp.py:347`):** `next_experiment()` groups candidates by exact JSON string of `pr[0]`. Two protocols predicting `packet_period_us = [10000]` and `[10100]` are within `_compare()`'s ±3% tolerance (`L212`), so observing `10000` keeps **both**—yet `next_experiment()` treats them as disjoint buckets and overestimates elimination power. Same flaw for overlapping channel/length sets (e.g., `[8, 12]` vs `[12]`). **Fix:** Build outcome-equivalence graphs using `_compare()` itself (for each candidate outcome `v`, compute the survivor set `S(v) = {c : _compare(feat, v, pred[c]) != 'contradiction'}`).
2. **Hidden uniform prior & unnormalized denominator (`hyp.py:355-357`):** Despite stating *"no prior"*, `expected_survivors` computes an expectation with weight `len(b)` per bucket and `w_none = 1` for `UNKNOWN`, dividing by `tot = sum(len(b)) + 1`. When `unknown` (candidates lacking a prediction for `feat`) is non-empty, `tot < len(names) + 1`, so the weights do not sum to the full hypothesis set. Moreover, `expected_survivors` favors lopsided splits less cleanly than **worst-case survivors (minimax)** or **Shannon information gain** (which avoids claiming an implicit prior when framed as minimax / worst-case partition size).
3. **Silent `[:12]` truncation when `not named` (`hyp.py:330`):** `cands = ranking["consistent"][:12]` drops candidates 13..N alphabetically before evaluating discriminating experiments, risking selecting an experiment that fails to split the remaining consistent pool.
4. **No time/cost tie-breaking or instrument-envelope gating (`hyp.py:368`, `derive.py:207-215`):** Tie-breaking uses `(from_existing_recording, -expected_survivors)` without factoring `seconds`, and `derive.py:FEASIBLE` hardcodes all 5 experiments for MPM-v2 without reading actual instrument capabilities.

### Area 9: Expanded Real-Capture Corpus Stress-Test
- **Codex corpus (`codex/hopdiag-corpus` @ `3ad89dc`):** Verified live (`test_payload_replay.py` and `test_real_corpus_manifest.py` both **PASS**, `RC=0`):
  - `REAL_CAPTURE_MANIFEST.json`: **598 items** (0 changed/missing), **126 capture entries** (70 bench-format with 0 unparsable `@raw` lines; 56 XN297Dump payload entries across **51 unique SHA-256 hashes**).
  - `PAYLOAD_REPLAY.json` (`observed-payload-replay/1`): **51 unique dumps**, **143,307 records**, 180 observed arrival scenarios + 180 loss variants.
  - Recovery ZIP (`SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip`): all **38 member hashes verified** (31 new payload fixtures, 1 exact alias, 6 non-payload members).
  - `RX_BEACON_FINAL_STOP.log.gz`: verified as stop-only transcript (1 command, 1 ack, 0 acquisition segments).
- **Still missing from the manifest:** The 5 brand-new raw ZBDongle-P hardware logs (~49,659 frames) and full uncropped `HOP_CHANNEL_VALIDATION.log` (24,273 frames) audited in Addendum A from the attached MPM-v2 archive (excluding `F35_capture.txt` which contains local workstation PII).
- **Real-world weaknesses exposed by the corpus that synthetic scenarios miss:**
  1. **Out-of-database protocol false leads:** In `test_import_real_dumps.py`, the operator's own F35 dumps still produce false leads (`MT99XX`, `MT99XX2`, `YuXiang`, `Shenqi2`, `V761`) because F35 is absent from the pinned DB commit; `hypotheses/2` correctly labels them "consistent, never confirmed", highlighting why `UNKNOWN` testing is essential.
  2. **Source-vs-air channel drift:** `944_15003015_new.3.txt` exhibits 14 channels not a subset of SGF22's 24 source-listed channels, causing a strict contradiction miss (real transmitters often use dynamic/ID-derived hop tables not statically enumerable from source).
  3. **Malformed/CRLF/partial/zero-length records:** Real enhanced-scanner dumps contain zero-length payloads, Bad CRC notices, CRLF line endings, and 1 malformed line out of 31,352—none of which appear in clean synthetic worlds.
  4. **Held-out engine gaps (`H3` / `H4`):** Single-channel 500k steering attribution and dual-sync bind-to-link transitions remain unsolved in the engine.

### Area 10: Cross-Agent Schema Compatibility & Duplication Audit

| Artifact / Interface | `fee04ac` (`research/hopdiag-ng-irx4-beta`) | `3ad89dc` (`codex/hopdiag-corpus`) | `f642a18` (`research/hopdiag-independent-audit`) | Status / Conflict |
|---|---|---|---|---|
| Instrument capabilities | `hdng-instrument-caps/1` (MPM-v2) + `hdng-instrument-capabilities/2` (IRX4) + hardcoded Python dicts | Unchanged from `6d128e8` | Proposed `hdng-instrument-contract/3` JSON schema | **Divergent (2 active schemas + Python hardcoding)** |
| Capture record envelope | `CAPTURE_RECORD_FORMAT.md` (`instrument_kind`, `instrument_name`, `provenance`) | Unchanged from `6d128e8` | Proposed `hdng-observation-envelope/1` | **Minor drift** (`instrument_name` mislabels emulated MPM-v2; `replay` omits `provenance` in identity) |
| Blind analysis engine | `passive/engine.py` (live/sim/replay) vs `hdng-import-blind/1` (imports) | Uses `hdng-import-blind/1` | Recommended unifying imports onto `passive/`+`blindrf/` | **Duplicated analyzer** |
| Hypothesis & planner | `hdng-hypotheses/2` & `hdng-next-experiment/2` | Still on `6d128e8` (`hypotheses/1`) | Noted `62bcc31` spot-check | **Merge semantics conflict in `test_import_real_dumps.py`** |
| Payload replay corpus | `REAL_CAPTURE_MANIFEST.json` (`6d128e8` version, unopened ZIP) | `observed-payload-replay/1` (`PAYLOAD_REPLAY.json`, 598 items) | Flagged unopened ZIP & stop-only log | **Unmerged branch** |
| Version & status docs | `BETA_STATUS.md` = `0.3.1-candidate`; `STATUS.md` = `0.2.0-candidate`; `ARCHITECTURE.md` = Phase 1 | `6d128e8` docs | Baseline preserved | **Contradictory docs** |

---

## 5. Evidence-Backed Integration Matrix

| Subsystem | Source Paths & Commits | Reusable Components | Validation Tier | Remaining Gaps | Prioritized Corrective Actions |
|---|---|---|---|---|---|
| **MPM-v2 Bench Adapter & Session Runner** | `host/instruments/mpmv2_bench_adapter.py`, `host/passive/instruments.py:LiveInstrument`, `host/hdcoll/runner.py` (`fee04ac`) | TX guard, 32-bit µs unwrapper, reset detector, `LiveInstrument`, `sim/bench_emulator.py` | **Emulator/Simulated** (`test_mpmv2_session.py` 12/12 PASS, `test_mpmv2_pty.py` PASS); **Live-Unvalidated** in app; **Hardware-Validated** only for raw ZBDongle-P enhanced 1M XN297 RX outside app | Leaks `self._bench` & `tf` in `finally:`; no MPM-v2 disconnect recovery; `test_mpmv2_pty.py`/`test_mpm_bench_capture.py` crash without `MPMV2_DIR` | **P0 (Blocker):** Close `self._bench` & `tf` in `Runner.run()` `finally:`; **P1:** Run live ZBDongle-P hardware smoke test through `hdng_app.py`; guard `MPMV2_DIR` in legacy tests |
| **IRX4 Receive-Only Firmware & Link** | `firmware/irx4_rx/hdrx.c`, `irx4_rx.ino`, `host/irx4/link.py`, `pysim.py` (`fee04ac`) | TX register/strobe guard, 4-chip SPI HAL, `pysim` (`fw=none`), `Irx4Instrument` | **Emulator/Simulated** (`test_irx4_firmware_sim.py` 47/47 bursts, 4000-cmd fuzz guard=0 PASS; `test_irx4_link.py` PASS); **Live-Unvalidated** on STM32 silicon | Zero hardware validation; blocking `Serial.write()` in `hal_write()`; CYRF6936 energy-only; A7105 3-wire SPI & nRF24 `SETUP_AW=0` unverified on silicon | **P0 (Blocker):** Execute `HARDWARE_VALIDATION_CHECKLIST.md` on physical IRX4 Plus; **P2:** Port non-blocking USB ring from `hopdiag/3.4.1`; hardware-verify `SETUP_AW=0` & A7105 3-wire SPI |
| **Capability & Capture-Record Contracts** | `host/instruments/caps/mpmv2-bench-zbdongle-p.json`, `host/irx4/caps/irx4-plus-hdng-rx.json`, `docs/beta/CAPTURE_RECORD_FORMAT.md` (`fee04ac`) | Immutable SHA-256 capture records, per-record `instrument_kind` & `provenance` | **Emulator/Simulated** (verified in `test_mpmv2_session.py`) | Two incompatible capability JSON schemas (`caps/1` vs `capabilities/2`); hardcoded `FEASIBLE` & `instruments()`; emulated MPM-v2 mislabeled in `instrument_name` | **P1:** Unify capability loading (read JSON instead of hardcoded dicts in `derive.py`/`hdng_app.py`); fix emulated `instrument_name` and `replay` identity |
| **Blind Analysis & Importer** | `host/passive/engine.py`, `host/blindrf/`, `host/imports/flow.py`, `formats.py` (`fee04ac` + `3ad89dc`) | `FREEZE.json`/`result.sha256` gate, untrusted-label quarantine, `byte_roles.py`, FEC/CRC16/whitening | **Recorded-Data Replay** (`test_import_real_dumps.py` PASS, `test_byte_roles.py` PASS, 18 Dec corpus 12 reproduced / 2 partial) | `flow.py` duplicates blind analysis (`hdng-import-blind/1`); open engine defects `H3` & `H4` | **P1:** Route `flow.py` through shared `byte_roles`/`blindrf` checks behind `FREEZE.json`; **P2:** Fix `H3` and `H4` |
| **Hypothesis & Experiment Planner** | `host/hypotheses/hyp.py`, `host/third_party/hopdiag_fingerprints_db/` (`fee04ac`) | `hdng-hypotheses/2`, explicit `UNKNOWN`, 2-support/1-distinctive rule, source citations | **Recorded-Data Replay** & **Emulator/Simulated** (`test_hypotheses.py` 19/19 PASS) | `json.dumps` bucketing ignores `_compare()` tolerances; unnormalized `tot` with `unknown`; `[:12]` truncation; no cost tie-break | **P1:** Replace `json.dumps` bucketing with `_compare()`-based survivor sets, fix normalization & remove `[:12]` cap |
| **Real-Capture Corpus & Replay** | `corpus/REAL_CAPTURE_MANIFEST.json`, `PAYLOAD_REPLAY.json`, `tools/build_payload_replay.py` (`3ad89dc`) | 598-item manifest, 51 unique XN297Dump fixtures (143,307 records), 38-member ZIP audit | **Recorded-Data Replay** (`test_payload_replay.py` PASS, `test_real_corpus_manifest.py` PASS) | Unmerged from `fee04ac`; missing 5 new raw ZBDongle-P logs & full `HOP_CHANNEL_VALIDATION.log` from MPM-v2 archive | **P0 (Blocker for unified testing):** Merge `codex/hopdiag-corpus` with `fee04ac` and reconcile `test_import_real_dumps.py`; **P2:** Ingest 5 new raw ZBDongle-P logs (excluding PII file) |
| **Discovery-to-Encoder Bridge** | `host/encoding/primitives.py`, `profile.py`, `verify_ota.py` (`fee04ac`); `reference_codec.py` (`370a175`); `experimental/kf8xx` (`acdf279`) | Generic profile-to-air-bytes encoder, throttle-rest interlock, OTA receive verifier, reference FEC/PN9 codec | **Emulator/Simulated** & **Recorded-Data Replay** (`test_encoding_vectors.py`, `test_tx_profile.py`, `test_verify_ota.py` all PASS) | No frozen post-discovery spec export connecting `hdcoll` results to `profile.py` / `verify_ota.py` | **P2:** Define minimal post-freeze spec export feeding `profile.py` + `verify_ota.py` |
| **GUI & Packaging** | `app/hdng_app.py`, `app/ui.html`, `tools/make_beta_package.py` (`fee04ac`) | Token-gated local HTTP server, wizard checklists, offline package with `SHA256SUMS.txt` (180/180 OK) | **Verified HTTP 200** directly (`curl`); Playwright loopback blocked by container proxy in this audit; **Live-Unvalidated** on Windows `0.3.1` | Stale `STATUS.md` / `ARCHITECTURE.md` / `derive.py` strings; Windows `0.3.1` operator re-run pending | **P1:** Reconcile stale docs & `derive.py` text; complete Windows operator smoke test |

---

## 6. Prioritized Corrective Action Roadmap

*(Scoped strictly within the existing collection/adapter/engine architecture—no redesign proposed.)*

### A. Release-Blocking Defects (Must Fix Before Calling `0.3.x` a Working Beta)
1. **Fix MPM-v2 serial-port & transcript handle leak (`host/hdcoll/runner.py:378-383`):** Close `self._bench` (and its underlying serial transport + transcript file handle) in `Runner.run()`'s `finally:` block, and add a regression assertion in `test_mpmv2_session.py` that runs two back-to-back MPM-v2 sessions on the same port.
2. **Merge `codex/hopdiag-corpus` (`3ad89dc`) into `research/hopdiag-ng-irx4-beta` (`fee04ac`):** Reconcile `host/tests/test_import_real_dumps.py` expectations for `hypotheses/2` and verify all corpus + hypothesis + MPM-v2 tests pass together.
3. **Execute hardware validation on the two physical instruments:**
   - First: live Sonoff ZBDongle-P hardware session through `hdng_app.py` / `runner.py` (establishes the first `HARDWARE-VALIDATED` collection session on proven bench firmware).
   - Second: `docs/beta/HARDWARE_VALIDATION_CHECKLIST.md` on physical IRX4 Plus (USB enumeration, 4-chip probe, non-emission check, CC2500 CS threshold, A7105 3-wire SPI, nRF24 CE-high RX, polling jitter).
4. **Fix `MPMV2_DIR` crashes in legacy tests & clean capture-record labeling:** Guard `MPMV2_DIR` with clean skips in `test_mpmv2_pty.py`, `test_mpm_bench_capture.py`, and `test_xn297_py.py`; fix `Recording.acquire()` so emulated MPM-v2 records do not claim `"MPM-v2 bench (Sonoff ZBDongle-P)"` and `replay` sets explicit `provenance` in `identity`.
5. **Reconcile stale documentation:** Update `STATUS.md`, `docs/ARCHITECTURE.md`, `docs/MPMV2_SONOFF_AUDIT.md`, and `host/hdcoll/derive.py:135,139` so version numbers, instrument support, and hardware-validation claims match `BETA_STATUS.md` (`0.3.1-candidate`).

### B. High-Value Engineering Fixes (Important for Correctness, Non-Redesign)
6. **Fix `hyp.py:next_experiment()` mathematics:** Replace `json.dumps` exact bucketing with `_compare()`-computed survivor sets, normalize `expected_survivors` (or report minimax worst-case survivors) properly when `unknown` candidates exist, remove the silent `[:12]` truncation, and break ties by experiment duration.
7. **Eliminate hardcoded capability dicts:** Read instrument capability JSONs into `app/hdng_app.py:instruments()` and `host/hdcoll/derive.py:FEASIBLE` (aligning `caps/1` and `capabilities/2` fields incrementally toward a single descriptor format) and add MPM-v2 disconnect recovery in `runner.py:recover()`.
8. **Close analytical parity gap in `host/imports/flow.py`:** Reuse `host/passive/byte_roles.py` and `host/blindrf/` check detectors inside `flow.py` behind the existing `FREEZE.json` gate so imported dumps get full byte-role and CRC16 analysis.

### C. Optional Improvements (Post-Beta Roadmap)
9. **Ingest the 5 new raw ZBDongle-P logs + full `HOP_CHANNEL_VALIDATION.log`** from the pinned MPM-v2 archive into `REAL_CAPTURE_MANIFEST.json` (excluding `F35_capture.txt` for PII) and add a thin `observed-payload-replay/1` loader for `hdcoll`.
10. **Harden `irx4_rx` firmware using `hopdiag/3.4.1` & chip-specific probes:** Port the non-blocking USB ring buffer from `mkdiag_usb.sh` / `hopdiag/3.4.1`, hardware-test nRF24 `SETUP_AW=0` 2-byte preamble sniffing, add A7105 calibration-flag checks, and add optional post-survey CYRF6936 known-family SOP/DATA_CODE probing.
11. **Wire the post-freeze discovery-to-encoder bridge:** Export a frozen intermediate spec from `hdcoll` results into `host/encoding/profile.py` and `verify_ota.py` so RX discoveries directly generate regression vectors for Codex's TX encoders, and fix held-out engine defects `H3` and `H4`.
