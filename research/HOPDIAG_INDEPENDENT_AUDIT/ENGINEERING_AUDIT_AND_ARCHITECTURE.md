# HOPDIAG-NG Independent Engineering Audit and Unified Architecture Proposal

> **Document status:** Independent engineering audit, packaged read-only as documentation.
> **Audit baseline:** `avgbob/RC-Protocol-Lab` `research/hopdiag-ng-irx4-beta` @ `6d128e8a8aac9d23003c4acaa7cbead9106e8d2b` (HOPDIAG-NG Collections `0.3.0-candidate`), plus the operator-supplied MPM-v2 archive (Addendum A).
> **Currency caveat:** Later commits on the same branch (`62bcc318`, `3bdb73b3`, `5889df18`, `fee04ac6f3af13e085bd49611a4c08a8c3b80f1c`, `0.3.1-candidate`) and on `codex/hopdiag-corpus` (`3ad89dc2`) were **not** re-audited for this package. Spot checks at `fee04ac6` show that some findings below have since been partly addressed; see `README.md` section "Currency note". Statements below describe the `6d128e8a` baseline unless stated otherwise.
> **Interfaces:** Every interface marked `hdng-instrument-contract/3`, `hdng-instrument-caps/3` or `hdng-observation/1` in this document is **PROPOSED — NOT YET IMPLEMENTED**. Implemented interfaces are `hdng-instrument-caps/1`, `hdng-instrument-capabilities/2` and (from `3bdb73b3`) `hdng-session/1`.

**Audit Date:** Saturday, December 19, 2026 (America/New_York, UTC-5)  
**Scope:** Independent, read-only engineering review of `avgbob/RC-Protocol-Lab`, `avgbob/DIY-Multiprotocol-TX-Module`, and `pascallanger/DIY-Multiprotocol-TX-Module`.  
**Constraints Observed:** Zero repository edits, zero firmware written or flashed, zero RF transmitted. All claims verified directly against git trees, source files, manifests, and live execution of standalone host tests in a read-only scratch clone.

---

## 1. Map of Accessible Repositories, Branches, Commits, and Reusable Components

### 1.1 Accessible Branches & HEAD Commit SHAs

#### `avgbob/RC-Protocol-Lab` (10 accessible branches)
| Branch | HEAD Commit SHA | Date (local/commit) | Ancestry vs `origin/main` & `irx4-beta` | Primary Role |
|---|---|---|---|---|
| `main` | `547b66890340cf5c2d693f2a010feeab0dd5b697` | 2026-12-18 | Base (`cc0c03e7` merge-base with research branches) | Upstream mod-4 census, XN297Dump AUTO fix validation (#1233), F35 captures |
| `research/hopdiag-ng-irx4-beta` | `6d128e8a8aac9d23003c4acaa7cbead9106e8d2b` | 2026-12-19 | 32 commits ahead of `cc0c03e7`; **superset of `phase1` and `auto-discover`** | Active HOPDIAG-NG Collections `0.3.0-candidate`: IRX4 RX firmware, collections GUI, blind importer, hypothesis layer, real-capture manifest |
| `research/hopdiag-ng-auto-discover` | `02872938ef88123b0e05a1ffe6140bba30be0258` | 2026-12-18 | 19 commits ahead of `cc0c03e7`; ancestor of `irx4-beta` | Passive discovery engine, byte roles, replay acceptance corpus |
| `research/hopdiag-ng-phase1` | `01f25d8419d60044e30a9da0194dc381bd40d747` | 2026-12-18 | 3 commits ahead of `cc0c03e7`; ancestor of `irx4-beta` | Initial HOPDIAG-NG Phase 1 pipeline & vendored deterministic engine |
| `research/hopdiag-protocol-fingerprint-db` | `f8b09b24e8ec72fce3fa0956dbbeaac972393ac2` | 2026-12-18 | 14 commits ahead of `cc0c03e7`; **NOT merged into `irx4-beta`** | Source-backed protocol fingerprint DB (`hopdiag/`), offline decoders, multi-device campaign, Codex addendum & adversarial audit |
| `research/engineering-handoff-package` | `370a175a9d1140743e5ee6f983bd3b740596090a` | 2026-12-18 | 14 commits ahead of `cc0c03e7`; **NOT merged into `irx4-beta`** | Standalone two-motor aircraft protocol spec, reference codec, 20 tests, provenance matrix (zero firmware) |
| `research/hopdiag-deterministic-discovery` | `404a7ff4a0950945d539fd61989650ba7f2fb68e` | 2026-12-18 | 1 commit ahead of `cc0c03e7`; vendored into `hopdiag-ng/host/third_party/hopdiag_discovery/` | Deterministic mathematical discovery & adaptive experiment-planning engine |
| `research/sgf22-unified-family-architecture` | `9786c4e27ea3d234002f96aa4002ada60fe380b9` | 2026-12-18 | Parallel research branch | SGF22 unified family architecture & adversarial review |
| `research/f35-stock-timing-completeness-20261217` | `f35ce5b6005d49c4fc1f666b1f54e6618b98117f` | 2026-12-17 | Parallel research branch | Stock F35 timing completeness audit |
| `research/v11-v13-rf-performance-audit-20261217` | `e66781c705252c03e9fe7a037249616f89e16c69` | 2026-12-17 | Parallel research branch | V11 vs V13 RF recovery phase-bias audit |

#### `avgbob/DIY-Multiprotocol-TX-Module` (30+ branches; key relevant branches)
| Branch | HEAD Commit SHA | Date | Role |
|---|---|---|---|
| `master` | `39254e5...` | 2026-12-08 | Fork default branch |
| `xn297dump-auto-fixes` | `0a44b6ff98868c017fbf0b0df0f4a7a47d634e8c` | 2026-12-18 | XN297Dump AUTO Phase 3 & channel-0 summary fixes (upstreamed in #1235) |
| `experimental/kf8xx` | `acdf2798bc28d9f8aaebc8224b24933e7d6a6819` | 2026-12-18 | KF8XX RF transport & bind-failure work |
| `sayzon-f35-v11-upstream-candidate` | `19d9455c026842604da8583bef4d9713f598a9bd` | 2026-12-17 | SAYZON F35 upstream PR candidate |
| `sayzon-f35-v13-experimental` | `0030585a9302fcad39c986c70af89b88bbd3eb58` | 2026-12-17 | F35 V13 experimental build |
| *(No IRX4 HOPDIAG-NG or host-controlled scanner branch exists in this repo)* | — | — | Confirmed via full remote branch listing |

#### `pascallanger/DIY-Multiprotocol-TX-Module` (upstream reference)
| Branch | HEAD Commit SHA | Date | Role |
|---|---|---|---|
| `master` | `a4c78ca12124577f30b6369b7509590bfd8e283b` | 2026-12-18 | Upstream MultiProtocol master (includes PR #1235 XN297Dump AUTO fix) |

### 1.2 Reusable Components Map (Verified in Source)

1. **MPM-v2 / Sonoff ZBDongle-P Instrument Stack** (on `origin/research/hopdiag-ng-irx4-beta` `6d128e8`):
   - `hopdiag-ng/host/instruments/mpmv2_bench_adapter.py` (326 lines): Fail-closed TX guard (`check_command()`), 32-bit µs clock unwrapper (`Unwrapper`), reset detection (`# mpm-v2 bench ready`), host `time.monotonic_ns` stamping, JSONL event logging. **Caveat:** hard external dependency on `$MPMV2_DIR/tools/bench/mpm_bench.py` (pinned `raphaelcoeffic/mpmv2` `cb6da608`).
   - `hopdiag-ng/host/instruments/clockmap.py`: Cross-instrument clock mapping.
   - `hopdiag-ng/host/mpmv2_tools/mpm_bench_capture.py`: Interactive capture logger with operator markers.
   - `hopdiag-ng/host/instruments/caps/mpmv2-bench-zbdongle-p.json`: Capability descriptor (`format: "hdng-instrument-caps/1"`), documents `rx.xn297`, `rx.raw` (up to 1,400 air bytes, carrier-sense start), 1 µs RF-core timer, CP2102N @ 921600 baud.
   - `hopdiag-ng/host/passive/instruments.py` (`LiveInstrument`, L207–266): **Already adapts `mpmv2_bench_adapter.py` to the passive discovery engine's `acquire(req)` contract**, but is **not wired into `hdcoll/runner.py` or `app/hdng_app.py`**.
2. **IRX4 Receive-Only Capture Stack** (`6d128e8`):
   - `hopdiag-ng/firmware/irx4_rx/hdrx.h`, `hdrx.c`, `irx4_rx.ino`, `sim/hdrx_sim.c`: Portable C receive-only firmware core with no TX verb, register-write TX guard (`hdrx_guard()`), STM32F103CB SPI2 + antenna-switch HAL, and host-compiled register-level chip simulator. Reproducible build (`bin/hdng-rx-irx4plus-0.2.0-candidate-UNTESTED.bin`, 25,016 bytes). **Zero hardware validation.**
   - `hopdiag-ng/host/irx4/link.py`, `instrument.py`, `pysim.py`, `caps/irx4-plus-hdng-rx.json` (`format: "hdng-instrument-capabilities/2"`): Allowlisted host command link, `Irx4Instrument.acquire(req)` routing across CC2500 / nRF24L01 / A7105 / CYRF6936, Python device model.
3. **Passive Discovery Engine & Replay Corpus** (`6d128e8`):
   - `hopdiag-ng/host/passive/` (`engine.py`, `byte_roles.py`, `instruments.py`, `corpus.py`, `emitters.py`, `obs_from_logs.py`, `report.py`, `evaluate.py`): Receive-only staged discovery engine, `ReplayInstrument`, `SynthInstrument`. Replays 18 Dec acceptance corpus (12 reproduced, 2 partial).
   - `hopdiag-ng/host/blindrf/` (`analysis.py`, `fec_search.py`, `channel_confidence.py`, `fingerprint_bridge.py`, `staged.py`): Blind FEC/PN9/CRC search and channel-confidence analysis.
   - `hopdiag-ng/host/third_party/hopdiag_discovery/`: Vendored deterministic engine from `research/hopdiag-deterministic-discovery`.
4. **Collections Store, Session Runner, Importer, Hypothesis Layer & GUI** (`6d128e8`):
   - `hopdiag-ng/host/hdcoll/store.py`, `runner.py`, `derive.py`: Immutable SHA-256 hashed captures, pause/stop/resume sessions, zip export/import, provenance stamping (`SIMULATED`, `RECORDED`, `LIVE-UNVALIDATED`), post-freeze `compare()` and `hypothesise()`.
   - `hopdiag-ng/host/imports/formats.py`, `flow.py`: Auto-detecting parsers (`XN297DumpText`, `BenchLines`) and label-agnostic import workflow.
   - `hopdiag-ng/host/hypotheses/hyp.py`: Non-probabilistic consistency/contradiction ranker against source-cited fingerprints + expected-survivor separating experiment selector (currently IRX4-hardcoded).
   - `hopdiag-ng/app/hdng_app.py` + `ui.html`: Local zero-dependency Python HTTP server + browser UI (currently hardcoded to `mode in ("sim", "irx4", "replay")` and IRX4 `CAPS`).
5. **Protocol Fingerprint Database & Source-Derived Decoders** (`origin/research/hopdiag-protocol-fingerprint-db` `f8b09b24`, vendored into `hopdiag-ng/host/third_party/hopdiag_fingerprints/` at `7523828`):
   - Verified via `git diff 7523828..f8b09b24 -- hopdiag/ source-derived-rx-models/`: **zero code/DB changes** in `hopdiag/` or `source-derived-rx-models/` after `7523828` (subsequent commits on `fingerprint-db` added multi-device campaign logs/amendments and Codex addendum under `research/HOPDIAG_PROTOCOL_FINGERPRINT_DB/`).

### 1.3 Stale Reports, Version Drift & Contradictions Flagged

| Artifact | Contradiction / Staleness | Verified Reality |
|---|---|---|
| `hopdiag-ng/docs/ARCHITECTURE.md` | Still describes Phase 1 architecture (`IRX4 Plus: HOPDIAG 3.4.1` active TX + `mpmv2-bench`); omits `firmware/irx4_rx`, `host/irx4/`, `hdcoll/`, `imports/`, `hypotheses/`, and `app/hdng_app.py` entirely. | Stale by 20+ commits; contradicts the receive-only IRX4 Collections architecture on `6d128e8`. |
| `hopdiag-ng/STATUS.md` & `docs/beta/CAPABILITIES_AND_LIMITS.md` vs `BETA_STATUS.md` | `STATUS.md` and `CAPABILITIES_AND_LIMITS.md` say `0.2.0-candidate` (and `STATUS.md` still calls IRX4 "the only capture instrument"); `BETA_STATUS.md` says `0.3.0-candidate`; `hdrx.h` defines `HDRX_VERSION "0.2.0-candidate"`. | Version strings drifted across `0.2.0`, `0.2.1`, and `0.3.0-candidate`. |
| `hopdiag-ng/docs/MPMV2_SONOFF_AUDIT.md` vs `host/instruments/caps/mpmv2-bench-zbdongle-p.json` | Audit doc header says "desk audit of the source only. No hardware was touched"; capability JSON records operator-reported hardware RX verification (`zbdongle-p-01`, 2026-12-18, 997/1002 CRC-valid F35 bind packets, fixture pending). | Audit doc was not updated after Dec 18 operator hardware captures. |
| `hopdiag-ng/corpus/REAL_CAPTURE_MANIFEST.json` | Marks `1196_33471553_SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip` as `"zip archive (not opened)"`, `"is_capture": false`, and `RX_BEACON_FINAL_STOP.log.gz` as `"text (format not identified)"`. | Zip actually holds **34 new primary XN297Dump capture files (~110,764 enhanced RX lines)**; `RX_BEACON_FINAL_STOP.log.gz` is a valid 4-line `mpm_bench_capture` control-only stop transcript. |

---

## 2. Proposed Unified Architecture

### 2.1 High-Level Component Architecture

```
+---------------------------------------------------------------------------------+
|                         Local Offline Collection GUI                            |
|                  (app/hdng_app.py + ui.html — zero cloud deps)                  |
|  [Instrument Selector: IRX4 (default) | Sonoff/MPM-v2 | Replay | Sim | Import]  |
+-------------------+-------------------------+-----------------------+-----------+
                    |                         |                       |
                    v                         v                       v
+-------------------------------+  +---------------------+  +---------------------+
|    Instrument Adapter Layer   |  |  Replay Adapter     |  | Untrusted Importer  |
|  (Shared Acquire Contract)    |  | (ReplayInstrument)  |  | (formats.py + zip)  |
|  - Irx4Adapter (irx4_rx)      |  | - Deterministic     |  | - Quarantines file  |
|  - Mpmv2Adapter (ZBDongle-P)  |  |   recorded fixtures |  |   names & user tags |
|  - SynthAdapter (sim worlds)  |  | - Strict provenance |  | - Parses XN297Dump, |
|  [Each declares CapDescriptor |  |   = RECORDED        |  |   bench transcripts |
|   + TX Guard + Clock Domain]  |  |                     |  |   (untrusted meta)  |
+---------------+---------------+  +----------+----------+  +----------+----------+
                |                             |                        |
                +--------------+--------------+------------------------+
                               |  RawCaptureArtifact + NormalizedObservationEnvelope
                               v
+---------------------------------------------------------------------------------+
|                  Immutable Collection Store (host/hdcoll/store.py)              |
|  - Read-only raw blobs + SHA-256 + command_log.jsonl + operator_events.jsonl    |
|  - Quarantined sidecar: untrusted_labels.json (UNREADABLE by Blind Engine)      |
+----------------------------------------+----------------------------------------+
                                         |
                                         v
+---------------------------------------------------------------------------------+
|               Shared Blind Analysis Pipeline (NO LABEL ACCESS)                  |
|  - Single unified engine for live, replay, AND imported raw/payload captures    |
|    (passive/engine.py + blindrf/ + byte_roles.py + generic chip decoders)       |
|  - Provenance-stamped findings: [PROVENANCE] x [EVIDENCE_LEVEL]                 |
+----------------------------------------+----------------------------------------+
                                         |
                     === CRYPTOGRAPHIC FREEZE GATE ===
                (result.json + SHA-256 -> FREEZE.json; immutable)
                                         |
           +-----------------------------+-----------------------------+
           v                                                           v
+---------------------------------------+   +-------------------------------------+
| Post-Freeze Hypothesis & Planner      |   | Post-Freeze Label Audit             |
| (host/hypotheses/hyp.py)              |   | (host/hdcoll/derive.py: compare)    |
| - Reads frozen result.json +          |   | - Reads untrusted_labels.json ONLY  |
|   protocol_fingerprints.json (cited)  |   |   after FREEZE.json hash verifies   |
| - First-class "UNKNOWN_PROTOCOL"      |   | - Produces label_comparison.json    |
|   candidate + explicit abstain logic  |   | - Never mutates result.json         |
| - Filters separating experiments by   |   +-------------------------------------+
|   SELECTED instrument CapDescriptor   |
+---------------------------------------+
```

### 2.2 MultiProtocol Tooling Host-Controllability Classification (Verified in `pascallanger/DIY-Multiprotocol-TX-Module` `a4c78ca`)

| MultiProtocol Tool | Source Location | How Controlled | Output Channel | Host-Controllable Live Backend? | Correct Role in HOPDIAG-NG |
|---|---|---|---|---|---|
| **XN297Dump** (`250K`, `1M`, `2M`, `AUTO`, `NRF`, `CC2500`, `XN297`) | `Multiprotocol/XN297Dump_nrf24l01.ino` (L20–970), `Multiprotocol.h` (L94, L406–414) | **Radio/TX-bay UI only.** Selected via `PROTO_XN297DUMP=63`, `sub_protocol`, and `option` bytes arriving in MProtocol serial frames (`0x54..0x57`) over **USART2** from the RC transmitter bay (`Multiprotocol.ino` L1744–2165). No host USB command parser exists. | **Output-only text** via `DEBUG_SERIAL` (`debug()`/`debugln()`, enabled only when compiled with `#define DEBUG_SERIAL`, `Validate.h` L40, L717). | **NO.** Cannot be commanded by a host PC over USB. | **Offline file importer only** (`host/imports/formats.py: XN297DumpText`), treating printed channel/bitrate/scramble lines as `tool_reported` metadata, not verified bytes. |
| **CC2500 Scanner** (`PROTO_SCANNER=54`) | `Multiprotocol/Scanner_cc2500.ino` (L16–146), `Telemetry.ino` (L269–276, L1041–1045) | **Radio/TX-bay UI only.** Blocking loop (`SCANNER_callback()` L96–131) exits only when `Update_All()` receives a protocol change from the transmitter bay. | Sends `MULTI_TELEMETRY_SCANNER` (type 11) packets over inverted serial telemetry back to the RC transmitter (`Telemetry.ino` L272–275). | **NO.** No USB host control or USB output stream. | **Not a HOPDIAG backend.** Equivalent capability is provided natively via host-controlled `rssiscan` on `irx4_rx` (CC2500) and `mpmv2` (CC2652P). |
| **MultiProtocol RX protocols** (FrSky/AFHDS2A/Bayang/DSM RX) | `Multiprotocol.ino` L830 | Radio/TX-bay UI only. | Decoded RC channel telemetry only; no raw RF bytes. | **NO.** | Out of scope for protocol discovery. |

### 2.3 Blind Analysis & Anti-Leakage Boundary
1. **Quarantine on Ingest:** When importing any file or zip, the importer computes SHA-256, stores the raw bytes read-only, strips the filename/directory path/user notes into `untrusted_labels.json`, and passes **only** an opaque capture ID + parsed bytes/timestamps into the blind engine.
2. **Allowed Generic Priors Inside Blind Analysis:** Chip-level physical framing decoders (`blindrf/fingerprint_bridge.py: decode_family()` — TI FEC/PN9, XN297, nRF24, CC2500, A7105) are permitted *only* under strict statistical false-positive control (`>= 3` distinct frames and `P(chance) * configs_tried < alpha`). Protocol names, channel tables, and TX-family signatures from `protocol_fingerprints.json` are **strictly forbidden** before freeze.
3. **Cryptographic Freeze Gate:** `hdcoll/derive.py: finish()` writes `result.json` and `FREEZE.json` (containing SHA-256 of `result.json`, engine version, and input capture SHA-256s).
4. **Post-Freeze Only:** `hyp.py` (fingerprint ranking + separating experiment) and `compare()` (label audit against `untrusted_labels.json`) refuse to run unless `FREEZE.json` validates, and write exclusively to separate files (`hypotheses.json`, `label_comparison.json`).

### 2.4 Capability-Aware Hypothesis & Experiment Planner
- **First-Class `UNKNOWN_PROTOCOL` Candidate:** Always present in `hypotheses.json`. Tracks features observed in the frozen blind result that contradict *all* database entries or lie outside database coverage.
- **Explicit Abstention:** Abstains whenever (a) `< 2` comparable features exist, (b) all uncontradicted candidates share identical predictions on all feasible experiments, or (c) the selected instrument cannot physically execute any separating experiment.
- **Instrument-Capability Filtering:** Replace the hardcoded IRX4 prose table in `host/hypotheses/hyp.py` (L160–169) with declarative experiment preconditions matched against the active `InstrumentCapabilityDescriptor`:
  - Example: A 1 Mbit/s blind rate-search or 120-byte raw capture experiment is **eligible** when `Sonoff/MPM-v2` is selected (`max_air_bytes=1400`, `carrier_sense_start=true` at 1M/2M), but **filtered out with explicit `instrument_limit` rationale** when `IRX4` is selected (`CC2500 <= 500 kbps, 61 bytes`; `nRF24 requires >= 24-bit sync, 32 bytes`).
  - Existing recordings in the collection are checked first (`from_existing_recording: true`) before asking the operator for a new capture.

---

## 3. Specific Data Contract Between Instrument Adapters and Shared Analysis Pipeline

Currently, `mpmv2-bench-zbdongle-p.json` (`hdng-instrument-caps/1`) and `irx4-plus-hdng-rx.json` (`hdng-instrument-capabilities/2`) use **incompatible schemas**, and `Irx4Instrument` vs `LiveInstrument` return loosely structured dicts. Unify them behind **`hdng-instrument-contract/3`**:

### 3.1 Unified Instrument Capability Descriptor (`hdng-instrument-caps/3`)
```json
{
  "format": "hdng-instrument-caps/3",
  "instrument_id": "irx4-plus-hdng-rx | mpmv2-bench-zbdongle-p | replay | synth",
  "display_name": "string",
  "tx_policy": "never | authorised-run-only",
  "validation_level": "simulated | recorded | live-unvalidated | hardware-validated",
  "transport": { "kind": "usb-cdc | cp2102n | replay | sim", "baud": 921600 },
  "clock_domain": {
    "id": "stm32_micros_polled | cc2652_rf_timer_1us | host_monotonic_ns | tool_delta_us",
    "unit_us": 1.0,
    "wrap_bits": 32,
    "reference_point": "sync_found_hw_timer | rx_dr_polled_minus_airtime | cs_buffer_backcompute | tool_reported",
    "jitter_bound_us": null,
    "reset_marker": "# mpm-v2 bench ready | # hdng-rx ready"
  },
  "chips": [
    {
      "chip_id": "cc2500 | nrf24 | a7105 | cyrf6936 | cc2652p",
      "freq_mhz_range": [2400, 2485],
      "step_khz": 1000,
      "bitrates_bps": { "mode": "range | discrete", "min": 1200, "max": 500000, "values": [] },
      "modulations": ["gfsk"],
      "max_capture_bytes": 61,
      "sync_bits_supported": [0, 16, 32],
      "carrier_sense_blind_rx": true,
      "rssi_calibrated_dbm": true,
      "reports_foff_khz": false,
      "evidence": { "tune": "source", "capture": "simulated", "level": "simulated", "timestamp": "simulated" }
    }
  ]
}
```

### 3.2 Acquisition Request & Command Log Entry
```json
{
  "request_id": "acq-0007",
  "kind": "rssiscan | rssitrace | rxraw | rx_protocol_decode",
  "operator_phase": "tx_only | bound_idle | control_step",
  "params": { "rate_bps": 250000, "ch": 52, "sync_hex": "e7e7e7e7", "len_bytes": 32, "min_dbm": -75, "seconds": 4.0 },
  "command_log": [
    { "seq": 1, "host_mono_ns": 1234567890, "dir": "tx_cmd | rx_line", "text": "rxraw 32 75", "guard_passed": true }
  ]
}
```

### 3.3 Normalized Observation Envelope (`hdng-observation/1`)
```json
{
  "format": "hdng-observation/1",
  "capture_id": "cap-0007",
  "raw_artifact_sha256": "hex64",
  "instrument_id": "mpmv2-bench-zbdongle-p",
  "chip_id": "cc2652p",
  "provenance": "SIMULATED | RECORDED | LIVE-UNVALIDATED | HARDWARE-VALIDATED",
  "outcome": "ok | empty_quiet | instrument_limit | no_response | device_reset | guard_refused",
  "outcome_note": "string (required when outcome != ok)",
  "clock_domain_id": "cc2652_rf_timer_1us",
  "device_resets_seen": 0,
  "records": [
    {
      "record_type": "raw_frame | payload_frame | rssi_bin | rssi_burst",
      "host_mono_ns": 1234567890,
      "device_t_us_unwrapped": 48120311,
      "dt_us": 3965,
      "ch": 52,
      "level_dbm": -48.0,
      "level_uncalibrated": null,
      "foff_khz": 3.2,
      "data_hex": "a4017f807f18001042",
      "data_level": "raw_air_bits | payload_bytes",
      "tool_reported_meta": { "scramble": "Y", "enhanced": true, "pid": 1 }
    }
  ]
}
```
**Key Invariant:** The shared blind analysis pipeline consumes **only** `NormalizedObservationEnvelope` records and `InstrumentCapabilityDescriptor`; it never inspects raw serial ports, instrument-specific line syntax, or `untrusted_labels.json`.

---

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
