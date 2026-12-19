# HOPDIAG-NG Integration Recommendations (Standalone)

> **Status:** Recommendations from the independent engineering audit. **Nothing here is implemented by this package.**
> **Baseline:** `avgbob/RC-Protocol-Lab` `research/hopdiag-ng-irx4-beta` @ `6d128e8a8aac9d23003c4acaa7cbead9106e8d2b` (`0.3.0-candidate`), plus Addendum A (operator-supplied MPM-v2 archive = `raphaelcoeffic/mpmv2` @ `cb6da60883eed6183e11b6d31d16efda0027a960` + added files).
> **Interfaces:** `hdng-instrument-contract/3`, `hdng-instrument-caps/3`, `hdng-acquisition-request/3` and `hdng-observation/1` are **PROPOSED — NOT YET IMPLEMENTED**. Implemented today: `hdng-instrument-caps/1`, `hdng-instrument-capabilities/2`, and `hdng-session/1` (added in `3bdb73b31d540ec83a98764410c1ab4c0a74c19c`).

## Currency note (spot checks after the baseline, not a re-audit)

The text of Sections 4–7 below is reproduced from the `6d128e8a` audit. Later commits changed some of the underlying facts:

| Baseline finding (`6d128e8a`) | Later state observed | Commit |
|---|---|---|
| MPM-v2 / Sonoff not wired into `hdcoll/runner.py` or `app/hdng_app.py`; `mode` limited to `sim`, `irx4`, `replay` | `mode="mpmv2"` is accepted by `hdcoll/runner.py` (`_open_mpmv2`, reusing `mpmv2_bench_adapter` and `LiveInstrument`) and by `app/hdng_app.py` (L229–271); capture records carry `instrument_kind`, `instrument_name`, `provenance`. Missing checkout now raises a clear `RuntimeError`/`ApiError`, but an mpm-v2 checkout (`MPMV2_DIR` or folder) is still required. **M3 is partly done in code**; live hardware use of this path is not evidenced. | `3bdb73b3`, `5889df18`, `fee04ac6` |
| `hyp.py` IRX4-hardcoded experiment table; no first-class unknown candidate | `hypotheses/2`: `next_experiment(..., feasible=..., instrument=...)` filters experiments the selected instrument cannot run; `UNKNOWN = "UNKNOWN (not in the database)"` is an always-open alternative. **M5 is partly done**; the mathematical basis of ranking/experiment choice was not re-verified here. | `62bcc318` |
| Manifest marks the rediscovered zip "not opened" and `RX_BEACON_FINAL_STOP.log.gz` "format not identified" | On `codex/hopdiag-corpus` @ `3ad89dc275e37d759153befcf5700871db0ee015` the zip is "zip archive (members inventoried in this manifest)" with 38 member entries (32 marked `is_capture: true`, including the duplicate `Pasted text(20261002-023406).txt`), and the stop log is "instrument stop-only transcript". On `irx4-beta` @ `fee04ac6` the manifest is unchanged from the baseline. **M1 is addressed on the Codex branch only, not merged into `irx4-beta`.** | `3ad89dc2` |
| Import pipeline separate (`hdng-import-blind/1`) | `host/imports/flow.py` @ `fee04ac6` still declares `ENGINE = "hdng-import-blind/1"`. **M4 still open** as far as this spot check shows. | `fee04ac6` |

Consequently the "highest-value next task" (M2 + M3) below should be re-scoped against `fee04ac6`: M3's wiring largely exists, so the remaining highest-value parts are the unified contract (M2) and verifying the 0.3.1 MPM-v2 path, alongside the hard blocker of zero IRX4 hardware validation.

## 4. Prioritized Integration Plan

| Milestone | Scope & Goal | File Areas to Change | Dependencies | Concrete Acceptance Tests |
|---|---|---|---|---|
| **M1: Corpus Manifest & Zip Unpacking Fix** | Open `1196_33471553_SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip` in manifest builder, deduplicate by SHA-256 (1 dup, 34 new), and fix 0-frame `mpm_bench_capture` transcript detection (`RX_BEACON_FINAL_STOP.log.gz`). | `hopdiag-ng/tools/build_real_corpus_manifest.py`, `hopdiag-ng/corpus/REAL_CAPTURE_MANIFEST.json`, `hopdiag-ng/host/tests/test_real_corpus_manifest.py` | None | `test_real_corpus_manifest.py` passes with 0 unopened zips, 34 new Oct 2–3 held-out XN297Dump entries indexed (1 duplicate explicitly flagged), and `RX_BEACON_FINAL_STOP.log.gz` classified as `bench transcript (control-only / 0 frames)`, `is_capture: false`. |
| **M2: Unified Capability Schema & Adapter Contract (`v3`)** | Migrate both `irx4-plus-hdng-rx.json` and `mpmv2-bench-zbdongle-p.json` to `hdng-instrument-caps/3`; normalize `Irx4Instrument`, `LiveInstrument`, `ReplayInstrument`, and `SynthInstrument` to emit `NormalizedObservationEnvelope`. | `hopdiag-ng/host/irx4/caps/`, `host/instruments/caps/`, `host/irx4/instrument.py`, `host/passive/instruments.py`, `host/instruments/mpmv2_bench_adapter.py` | None | Schema validator test passes for all 4 adapters; `test_irx4_link.py`, `test_irx4_firmware_sim.py`, and `test_collections_replay.py` pass unchanged. |
| **M3: Wire Sonoff/MPM-v2 into Collection Runner & GUI + Remove Hard `$MPMV2_DIR` Crash** | Add `mode="mpmv2"` to `hdcoll/runner.py`, `derive.py` (`PROVENANCE`), and `app/hdng_app.py` + `ui.html` instrument selector (IRX4 default, Sonoff/MPM-v2 optional). Vendor/pin minimal serial bench client or fail cleanly with actionable setup message when `MPMV2_DIR` is absent. | `hopdiag-ng/host/hdcoll/runner.py`, `derive.py`, `app/hdng_app.py`, `app/ui.html`, `host/instruments/mpmv2_bench_adapter.py` | M2 | `test_mpmv2_pty.py` and `test_mpm_bench_capture.py` pass without manual `MPMV2_DIR` crash (via PTY mock or vendored client); `test_app_gui.py` verifies switching between IRX4 and Sonoff/MPM-v2 updates displayed capabilities and provenance badges. |
| **M4: Unify Blind Import Pipeline with Shared Analysis Engine** | Replace duplicate miniature byte-role/checksum logic in `host/imports/flow.py` (`hdng-import-blind/1`) with shared `passive/byte_roles.py` + `blindrf/` operating on `NormalizedObservationEnvelope`, while keeping strict `FREEZE.json` anti-leakage gate. | `hopdiag-ng/host/imports/flow.py`, `host/imports/formats.py`, `host/passive/byte_roles.py` | M2 | `test_import_real_dumps.py` passes; re-importing the 34 newly indexed Oct 2–3 XN297Dump files produces deterministic frozen blind results identical whether filenames are randomized or kept intact (anti-leakage test). |
| **M5: Capability-Aware Hypothesis & Experiment Planner + `UNKNOWN_PROTOCOL`** | Parameterize `host/hypotheses/hyp.py` with active `InstrumentCapabilityDescriptor`; add explicit `UNKNOWN_PROTOCOL` candidate; wire into GUI next-step panel for both IRX4 and MPM-v2. | `hopdiag-ng/host/hypotheses/hyp.py`, `host/hdcoll/derive.py`, `app/ui.html` | M2, M3 | Unit test proves: (a) 1 Mbit/s blind experiment is recommended for MPM-v2 and filtered out with reason for IRX4; (b) out-of-DB synthetic transmitter ranks `UNKNOWN_PROTOCOL` first and abstains from false matches. |
| **M6: Held-Out Engine Defect Fixes (`H3` control attribution, `H4` dual-sync bind/link)** | Fix steering byte loss on 500k single-channel (`H3`) and add post-bind sync re-acquisition when bind and flight use different sync words (`H4`). | `hopdiag-ng/host/passive/engine.py`, `host/passive/extra_stages.py`, `host/tests/test_irx4_heldout.py` | M2 | `heldout_first_run.json` rerun shows `wrong: []` on `H3` and decoded link channels + control bytes on `H4`, with zero regression on `test_collections_replay.py` (12 reproduced, 2 partial). |
| **M7: Hardware Validation Gate (IRX4 Bench Checklist) & Doc Reconciliation** | Execute `docs/beta/HARDWARE_VALIDATION_CHECKLIST.md` on physical IRX4 Plus (receive-only, TX guard verified, CC2500/nRF24/A7105/CYRF bench tests); reconcile `ARCHITECTURE.md`, `STATUS.md`, `CAPABILITIES_AND_LIMITS.md`, `BETA_STATUS.md`. | `hopdiag-ng/docs/`, `host/irx4/caps/irx4-plus-hdng-rx.json`, `results/` | M3, M5, M6 + Operator hardware | Checklist signed with recorded bench captures; `hardware_validated` flipped to `true` ONLY for chips/modes with committed bench fixtures. |

---

## 5. Validation Matrix

| Subsystem | **Simulated** | **Recorded (Offline/Replay)** | **Live-Unvalidated** | **Hardware-Validated** | Primary Evidence (Paths / Commits / Tests) |
|---|---|---|---|---|---|
| **IRX4 Receive-Only Firmware (`irx4_rx`)** | Register-level C chip models (`hdrx_sim.c`) + TX guard (0 trips, 47/47 bursts) | N/A | Compiled binary (`25,016 B`, `0.2.0-candidate-UNTESTED.bin`) | **NONE** | `firmware/irx4_rx/hdrx.c`, `sim/hdrx_sim.c`; `test_irx4_firmware_sim.py` (**PASS live**, `6d128e8`) |
| **IRX4 Host Link & Adapter (`host/irx4/`)** | 45 rejected command attempts, disconnect/recovery, CC2500/nRF24/A7105/CYRF routing | N/A | USB-CDC serial path (`link.py`) unexercised on physical IRX4 running `irx4_rx` | **NONE** (native USB proven only on separate HOPDIAG 3.4.1 TX firmware) | `host/irx4/link.py`, `instrument.py`; `test_irx4_link.py` (**PASS live**), `test_irx4_families.py` |
| **MPM-v2 / Sonoff Adapter (`mpmv2_bench_adapter.py`)** | PTY mock tests (`test_mpmv2_pty.py`, `test_mpm_bench_capture.py` — **fail locally without `$MPMV2_DIR`**) | 18 Dec ZBDongle-P captures replayed via `ReplayInstrument` (`test_collections_replay.py`) | Standard XN297, 250k, unscrambled, ACK-after-TX timing (~70 µs re-arm) | **Partial:** ZBDongle-P enhanced XN297 1M RX on supplied F35 address/ch + 18 Dec raw captures | `host/instruments/caps/mpmv2-bench-zbdongle-p.json`, `tests/acceptance_corpus/20261218/` |
| **Passive Discovery Engine (`host/passive/`, `blindrf/`)** | Synthetic worlds (`demo250k`, `H1..H6`, unseen sim 2/2); `H3` wrong control byte, `H4` unresolved dual-sync | 18 Dec corpus: 12 reproduced, 2 partial; Grok `4eb1dee` corpus: 39/41 agree, 0 contradicted | Unseen real transmitter on live hardware | **NONE** (no unseen real TX discovered live yet) | `results/irx4_candidate_20261219/test_results.txt`, `heldout_first_run.json` |
| **Untrusted-Label Importer (`host/imports/`)** | Non-capture rejection, ambiguity/abstention tests | Real XN297Dump text & bench lines (`test_import_real_dumps.py` **PASS live**) | N/A (offline) | N/A (offline) | `host/imports/formats.py`, `flow.py`; `test_import_real_dumps.py` |
| **Fingerprint DB & Decoders (`hopdiag/`)** | Synthetic codec tests | 8 real-log-verified test vectors (`b802bcb`), `AUTO_SCAN_01` FEC/PN9 decode (`7523828`) | N/A (offline DB) | **Confirmed** operational-ID & E2 RX3 solo blind scoring PASS (240/240 bits, `ff96ed7`) | `research/hopdiag-protocol-fingerprint-db` (`f8b09b24`), vendored in `hopdiag-ng/host/third_party/` |
| **Hypothesis & Experiment Planner (`hyp.py`)** | Identical-prediction abstention, existing-recording preference | Ambiguous real dump (4 candidates → proposes `packet_period_us`, 1.50 expected survivors) | IRX4-hardcoded experiment execution on hardware | **NONE** | `host/hypotheses/hyp.py`, `test_import_real_dumps.py` (**PASS live**) |
| **Collections Store & GUI (`hdcoll/`, `app/hdng_app.py`)** | Full workflow self-test, `test_collections.py`, `test_app_gui.py` (Python 3.11–3.13) | Replay inside collections (`test_collections_replay.py`) | Windows `0.2.0+` operator re-run still **open** after `0.1.0` Thread-stall fix; MPM-v2 mode absent | **NONE** | `docs/beta/BETA_STATUS.md`, `app/hdng_app.py` |
| **MultiProtocol `XN297Dump` & `Scanner`** | N/A | `XN297Dump` logs parsed offline | N/A | Radio-UI operation verified in upstream MPM; **NOT host-controllable** | `upstream-MPM` `a4c78ca`: `XN297Dump_nrf24l01.ino`, `Scanner_cc2500.ino`, `Telemetry.ino` |

---

## 6. Main Technical Risks, Contradictions, Unknowns, Corpus Findings & Beta Blockers

### 6.1 Corpus Inventory Audit Findings (Specific Required Investigations)
1. **`1196_33471553_SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip`** (`sha256: a0c44e1452b588c91b426453d33d74305b09f8749cd06d82936d834505cf5e27`, 372,093 bytes):
   - **Manifest Error:** Marked `"format": "zip archive (not opened)"`, `"is_capture": false`, `"split": "heldout"` in `hopdiag-ng/corpus/REAL_CAPTURE_MANIFEST.json`.
   - **Verified Contents:** Contains **38 members** (35 files under `original_uploads/` plus `README.md`, `SHA256SUMS.txt`, `capture_inventory.csv`) totaling **110,764 `enhanced_Rx_lines`**.
   - **Deduplication Result (SHA-256 against entire repo):**
     - **Exact duplicate (1 of 35):** `original_uploads/Pasted text(20261002-023406).txt` (`sha256: ad513d4f3d6c...`) matches `1231_36495742_TX1_080092_XN297Dump_AUTO_2026-10-02.1.txt` (scan/config, 0 enhanced RX lines).
     - **NEW primary capture material (34 of 35):** Not present unpacked anywhere else in `RC-Protocol-Lab`! Includes 1,000+ line `RX: ... C=24 Enhanced ... P(9)=` dumps, a 2,022-line `P:` payload dump, and a 301 KB PuTTY log (`Pasted markdown(20261003-142209).md`). **Must be incorporated into the held-out real corpus.**
2. **`RX_BEACON_FINAL_STOP.log.gz`** (`sha256: 1dd3128b3bbfb796654339bbe118b50bc1bab97c747b3f26ff61aea723465226`, 230 bytes compressed, 332 bytes raw):
   - **Verified Contents (4 lines total):** `# session start: mpm_bench_capture ... a serial port, baud 921600`, `> stop`, `< @ok stop tx=0 rx=0 err=0`, `# session end`.
   - **Verdict:** `"is_capture": false` is **CORRECT** (zero RF packets). However, its format string `"gzip of: text (format not identified)"` is a **format-detector bug** in `build_real_corpus_manifest.py` — it is a valid `mpm_bench_capture` control-only transcript and should be classified as such.

### 6.2 Hard Blockers to Calling This a Working Beta
1. **Zero IRX4 Hardware Validation (Hardest Blocker):** `firmware/irx4_rx` has never been flashed or run on an actual IRX4 Plus. Polling jitter, CC2500 carrier-sense threshold calibration, STM32F103CB SPI2/A7105 3-wire `hal_spi_read3w()` timing, nRF24 CE-tied-high RX entry, and USB-CDC throughput under burst traffic are all **unmeasured on silicon**.
2. **MPM-v2 / Sonoff Disconnected from Collections & GUI:** `app/hdng_app.py` (L36, L229) and `hdcoll/runner.py` (`_make()`) only support `sim`, `irx4`, and `replay`, and `mpmv2_bench_adapter.py` crashes with `KeyError: 'MPMV2_DIR'` unless an external checkout of `raphaelcoeffic/mpmv2` is manually configured.
3. **Incompatible Capability Schemas & IRX4-Hardcoded Experiment Planner:** `hdng-instrument-caps/1` vs `hdng-instrument-capabilities/2` cannot be consumed uniformly; `hyp.py` cannot filter or propose MPM-v2-specific experiments and lacks a first-class `UNKNOWN_PROTOCOL` candidate.
4. **Split Blind Analysis Pipelines:** Imported captures run through a miniature separate analyzer (`host/imports/flow.py`) instead of the shared `passive/` + `blindrf/` engine, risking divergent findings and duplicated bugs.
5. **Open Held-Out Engine Defects (`H3` & `H4`):** In `heldout_first_run.json`, `H3` produced a wrong control-byte attribution and `H4` failed to resolve link channels/controls when bind and link use different sync words.
6. **Windows Operator Verification Still Open:** `BETA_STATUS.md` notes `0.2.0+` has not yet been re-verified end-to-end on the operator's Windows PC after the `0.1.0` Python 3.12 thread-stall fix.

---

## 7. Single Next Engineering Task with Highest Practical Value

**Task: Implement Milestone M2 + M3 (Unified `hdng-instrument-caps/3` Contract & Wire Sonoff/MPM-v2 as an Optional Instrument into `hdcoll/runner.py` and `app/hdng_app.py`, with Zero-Crash Packaging).**

### Why This Single Task Has the Highest Practical Value
- **Immediate Real-Hardware Value Without Flashing IRX4:** The Sonoff ZBDongle-P running unmodified `mpm-v2` bench firmware is the **only instrument already hardware-verified on the operator's bench** (and `LiveInstrument` + `mpmv2_bench_adapter.py` already exist!). Wiring it into the Collections GUI/Runner behind the unified `v3` contract immediately turns HOPDIAG-NG from a simulation-only IRX4 prototype into a **working, live-hardware-capable collection tool** today, while simultaneously establishing the exact adapter interface that IRX4 will plug into once flashed.
- **Unblocks M4 and M5 Cleanly:** Establishing `hdng-instrument-caps/3` and `NormalizedObservationEnvelope` removes the schema schism between IRX4 and MPM-v2 so the hypothesis planner (`hyp.py`) and blind importer (`imports/flow.py`) can immediately become instrument-agnostic.

### Concrete Acceptance Criteria
1. Both `irx4-plus-hdng-rx.json` and `mpmv2-bench-zbdongle-p.json` validate against `hdng-instrument-caps/3` (preserving distinct `clock_domain`, `tx_policy`, and `validation_level` fields).
2. `app/hdng_app.py` and `hdcoll/runner.py` accept `mode="mpmv2"` alongside `"irx4"`, `"replay"`, and `"sim"`, keeping IRX4 as the default for IRX4-only users and showing accurate per-instrument capability tables and provenance badges (`LIVE-UNVALIDATED` vs `HARDWARE-VALIDATED` per capability).
3. `test_mpmv2_pty.py`, `test_mpm_bench_capture.py`, `test_irx4_link.py`, `test_collections_replay.py`, and `test_app_gui.py` all pass out-of-the-box without crashing on a missing `MPMV2_DIR` environment variable.
