# HOPDIAG-NG Independent Roadmap Delta Audit

**Date:** 2026-12-19 (EST / UTC-5)  
**Scope:** Read-only delta audit against the current roadmap across the latest remote heads of `research/hopdiag-ng-irx4-beta`, `codex/hopdiag-tx`, and `codex/hopdiag-corpus` in `avgbob/RC-Protocol-Lab`.  
**Historical investigations not repeated:** `6d128e8` baseline audit, MPM-v2 archive inventory, `fee04ac` audit, and the `do_version` / IRX4 bootloader compatibility investigation (all published on `research/hopdiag-independent-audit` @ `f240f090f4cc`).  
**Guardrails observed:** Strictly read-only. No repository files modified, no merges performed, no hardware contacted, no firmware flashed, no RF transmitted.

---

## Executive Verdict

**Verdict: Major software integration milestone achieved (three branches converged at `1b5f3615aad4`), but NOT yet hardware-validated or ready for field beta.**

Since `fee04ac`, RX (`research/hopdiag-ng-irx4-beta`), TX (`codex/hopdiag-tx`), and Corpus (`codex/hopdiag-corpus`) have converged onto `research/hopdiag-ng-irx4-beta @ 1b5f3615aad4`:
- Offline RX→TX handoff (`hdng-rx-tx/1`), protocol assessment (`hdng-protocol-spec/1`), offline TX service (`hdng-tx-service/1`), and capability-aware passive follow-up (`followup-plan/2`) now execute end-to-end on recorded replay and simulated worlds without manual glue.
- `Hypotheses/4` (`ea0ea11`) moves positive identification from `0/45` (under `Hypotheses/3`) to `4/52` correct (`SGF22`), `0` false identifications, `48` abstained on the expanded real-capture corpus.
- Vendoring `mpmv2_cb6da60` (`2c9d0c3`) removes the external `MPMV2_DIR` dependency for `test_mpmv2_session.py`.

**Blocking gaps remaining before hardware beta / integrated acceptance:**
1. **Zero hardware validation** on both the Sonoff ZBDongle-P (`mpmv2`) and physical IRX4 Plus (`hdng-rx`) paths.
2. **Unfixed serial-port & transcript file handle leak** in `host/hdcoll/runner.py:299-303, 399-404` (`_open_mpmv2` never closes `self._bench` or `tf` in `finally:`).
3. **Root-cause `corpus_gap` evidence-list mutation** in `host/passive/engine.py:994, 1034` (masked by a special-case exemption in `host/tx/bridge.py:97`).
4. **Zero genuinely independent held-out acceptance fixtures** left for the identification and discovery rules (explicitly acknowledged in `docs/beta/BETA_STATUS.md` and `tools/eval_identification.py:10`).
5. **Unreconciled contract/status drift** (`DERIVED` mapped to `"inferred"` in `hdng-rx-tx/1` vs `"measured"` in `hdng-protocol-spec/1`; `corpus_gap` flattened to `"no_response"` in `contract.py`; `hdng-instrument-caps/3` not yet adopted by runtime code).

---

## Latest Remote Head Inventory & Test Matrix

| Remote Ref | HEAD SHA | Timestamp (EST) | Role / Merge State |
|---|---|---|---|
| `origin/research/hopdiag-ng-irx4-beta` | `1b5f3615aad4` | 2026-12-19 14:39:45 | **Integrated superset** — merged `codex/hopdiag-corpus @ 3ad89dc` (`c899c9c`) and `codex/hopdiag-tx @ 79f46c4` (`040a852`), plus `Hypotheses/4` (`ea0ea11`), `followup-plan/2` (`ed1d8e6`), and `test_followup_improvement` (`1b5f361`) |
| `origin/codex/hopdiag-tx` | `79f46c49b0a6` | 2026-12-19 14:33:49 | Fully merged into `1b5f3615aad4`; trails `1b5f3615aad4` by 22 files (lacks corpus merge, `Hypotheses/4`, `followup-plan/2`, `test_followup_improvement`) |
| `origin/codex/hopdiag-corpus` | `3ad89dc275e3` | 2026-12-19 10:53:33 | Fully merged into `1b5f3615aad4` (`c899c9c`); no new commits since prior audit |
| `origin/research/hopdiag-independent-audit` | `f240f090f4cc` | 2026-12-19 13:34:44 | Audit baseline + proposed v3/v1 contract schemas |
| `origin/main` | `547b66890340` | 2026-12-18 13:46:48 | Upstream main (pre-HOPDIAG-NG beta) |

### Executed Read-Only Verification Summary (on isolated exports of `1b5f3615aad4`)

| Check / Test Suite | Evidence Level | Result | Notes |
|---|---|---|---|
| `test_tx_followup_interop.py` | `emulator/simulated` | **PASS** | 5 TX requests, 1 RX action, 0 refused, 2 new captures; acquisition ≠ resolution verified |
| `test_followup_improvement.py` | `emulator/simulated` | **PASS** | `demo250k` missing properties 5 → 2 (`check_coverage`, `inner_check`, `bind_transition` gained frozen findings; `duplicates` & `failsafe` abstained); 1 Mbit/s abstains on 7 requests |
| `bridge.handoff()` + `reviewed_profile()` probe on `1b5f3615aad4` replay | `recorded-data replay` | **PASS** | Passes via `bridge.py:97` exemption for `A069` (`corpus_gap`); failed on pre-fix `8a18516` with `Rejected: incomplete evidence: fields` |
| `test_rx_build_inspection.py` | `recorded-data replay` | **PASS** | Cross-platform hook suppression, inspection-only wrapper, packaged body SHA verified |
| `test_tx_profile.py`, `test_encoding_vectors.py`, `test_verify_ota.py` | `recorded-data replay` | **PASS** | `FAILURES: 0` across all 3 suites |
| `test_hypotheses.py`, `test_import_real_dumps.py`, `test_followup.py`, `test_identify.py`, `test_transition_controls.py`, `test_vendored_mpmv2.py`, `test_mpmv2_session.py` (no `MPMV2_DIR`) | `emulator/simulated` + `recorded-data replay` | **PASS** | `FAILURES: 0`; `test_mpmv2_session` passes in 173 s using vendored `mpmv2_cb6da60` |
| `tools/eval_identification.py` | `recorded-data replay` | **PASS** | `4` correct (`SGF22`), `0` incorrect, `48` abstained across 52 dumps/sessions |
| `test_protocol_spec_schema.py` & `test_contract_envelope.py` | schema validation | **SKIP / FAIL** | Require optional `jsonschema` package (not installed in environment) |
| `test_protocol_spec.py` & `test_rx_tx_bridge.py` (VM binary) | `emulator/simulated` | **NOT RUN (no `g++`)** | Require compiled C++ `sim/unit_host` binary; Python-level bridge & profile checks passed |
| `test_historical_tx_assessment.py` & `test_payload_replay.py` (in non-git archive) | `recorded-data replay` | **FAIL (git-coupled)** | Hardcode `git show 3ad89dc:...` / `git show HEAD:...` so they fail outside a git checkout |
| `test_app_gui.py` | `emulator/simulated` | **FAIL (env)** | `hdng_app.py` serves HTTP 200 (52,980 B) locally; Playwright `goto` hit `ERR_HTTP_RESPONSE_CODE_FAILURE` in sandboxed Chromium |

---

## Prioritized Findings & Acceptance Criteria

### P0 — Release / Integration Blockers

| ID | Area | Finding & Exact Source Reference | Measurable Acceptance Criteria |
|---|---|---|---|
| **P0-1** | 1, 3 | **`corpus_gap` mutated into `fields` / `byte_roles` / `control_fields` evidence list.** `host/passive/engine.py:994` stores the mutable list `evid` in `fields` without copying; `control_fields()` at `engine.py:1034` executes `evid.append(aid)` even when `self.raw()` returns `outcome == "corpus_gap"` (`A069` on `20261218` replay). `host/tx/bridge.py:97` (`79f46c4`) hides this via a hardcoded 3-finding exemption (`name in ("fields", "byte_roles", "control_fields")`). | Copy `list(evid)` at `engine.py:994, 1001, 1067`; only append `aid` when acquisition outcome is `completed` (record `corpus_gap` steps separately in `experiments_run`); remove the 3-finding exemption at `bridge.py:97` and verify `bridge.handoff()` passes on `20261218` replay with strict all-completed evidence checks. |
| **P0-2** | 2, 8 | **Unfixed MPM-v2 serial-port & transcript file handle leak.** `host/hdcoll/runner.py:299-303` opens `tf` and `self._bench` in `_open_mpmv2()`, but `Runner.run()`'s `finally:` block (`runner.py:399-404`) only closes `self.link`. On Windows/Linux hardware, the second session fails with port-in-use. | Close `self._bench` (underlying serial port) and `tf` in `Runner.run()`'s `finally:` block; add a unit test asserting `bench.close()` and `tf.closed is True` after both normal completion and exception paths. |
| **P0-3** | 1, 4 | **Zero hardware validation across both RX instruments and all TX paths.** `docs/beta/BETA_STATUS.md` confirms `hardware-validated` evidence is `none` for both `irx4` (`hdng-rx`) and `mpmv2` (Sonoff ZBDongle-P). `hdng-tx-service/1` is offline-only (`hardware_tx_enabled: false`, `armed: false`). | Complete `docs/hardware/SONOFF_FIRST_SESSION.md` and `docs/hardware/IRX4_VALIDATION_SEQUENCE.md` (starting with the 5-minute USB-only zero-RF gate) and archive raw transcripts + SHA-256 hashes before changing any `live-unvalidated` label to `hardware-validated`. |
| **P0-4** | 6, 7 | **Zero independent held-out acceptance fixtures.** `tools/eval_identification.py:10` and `docs/beta/BETA_STATUS.md` explicitly acknowledge that all 52 corpus items and earlier held-out worlds have already been inspected during engine/naming-rule design. | Freeze an external, untouched held-out fixture set (starting with the unindexed raw ZBDongle-P logs in the MPM-v2 archive plus ≥3 newly recorded or independently sourced XN297/CC2500/A7105/CYRF captures never viewed during rule tuning) and run a single-shot sealed evaluation harness before promoting `Hypotheses/4` or discovery gates. |

### P1 — High-Value Alignment (Pre-Beta Recommended)

| ID | Area | Finding & Exact Source Reference | Measurable Acceptance Criteria |
|---|---|---|---|
| **P1-1** | 1, 2 | **Status taxonomy drift between `hdng-rx-tx/1` and `hdng-protocol-spec/1`.** `host/tx/bridge.py:90` maps `DERIVED → "inferred"` and fallback `→ "unknown"`; `host/tx/protocol_spec.py:83` and `docs/contract/RX_TX_INTERFACE.md` (C4) map `DERIVED → "measured"` and fallback `→ "unresolved"`. | Align `bridge.py:90` and `schema/hdng-rx-tx-1.schema.json` (or explicitly version `hdng-rx-tx/2`) so `DERIVED` and `unresolved`/`contradicted` have one consistent meaning across both TX contracts, verified by a schema test. |
| **P1-2** | 2, 3 | **`corpus_gap` flattened to `"no_response"` in observation envelope projection.** `host/hdcoll/contract.py:30-31, 95-100` maps native `corpus_gap` to proposed `outcome: "no_response"`, conflating an archive omission with hardware silence/timeout. | Add `"corpus_gap"` to `hdng-observation-envelope-v1.schema.json` `outcome` enum (alongside `"sim_device_us"` in `clock_domain_id` and `"post_sync_bytes"` in `data_level`), remove the lossy fallback in `contract.py`, and run `test_contract_envelope.py` in CI with `jsonschema`. |
| **P1-3** | 2, 8 | **Runtime still uses fragmented v1/v2 capability files + hardcoded Python tables.** `host/hdcoll/derive.py:202` (`FEASIBLE`), `host/hdcoll/followup.py:42-58` (`PROPERTIES`), and `app/hdng_app.py` hardcode instrument capabilities separately from `host/instruments/caps/mpmv2-bench-zbdongle-p.json` (v1) and `irx4` caps (v2). | Generate `hdng-instrument-caps/3` descriptors via a tested converter and make `derive.py`, `followup.py`, and `hdng_app.py` read operation-level capability & validation flags from the v3 descriptor as the single source of truth. |
| **P1-4** | 1, 8 | **`hdng-rx-tx/1` locked to `mode == "replay"` & single hardcoded template.** `host/tx/bridge.py:69-71` rejects `irx4`, `mpmv2`, and `followup` sessions; `_construct_profile()` (`bridge.py:135-190`) hardcodes `two_motor_toy_aircraft`, `ch == 52`, `rate == 250000`, `throttle=[5]`, `steering=[8]`. | Generalize `handoff()` provenance gating to accept `HARDWARE-VALIDATED` live/follow-up sessions once hardware-qualified (keeping `SIMULATED` and `LIVE-UNVALIDATED` blocked from live TX), and decouple `_construct_profile()` from literal KF8XX constants via `hdng-protocol-spec/1`. |
| **P1-5** | 8 | **Branch drift & git-coupled tests.** `origin/codex/hopdiag-tx @ 79f46c49b0a6` trails `1b5f3615aad4` by 22 files; `docs/TX_HANDOFF.md:6` still claims merge-base `6d128e8`; `STATUS.md:3` still says `0.2.0-candidate`; `test_historical_tx_assessment.py:19` and `test_payload_replay.py:77` shell out to `git show`, failing in packaged/exported trees. | Fast-forward or retire superseded branches after integrating onto one main development branch; update `STATUS.md` and `docs/TX_HANDOFF.md`; guard or replace `git show` assertions with packaged manifest hashes in `test_historical_tx_assessment.py` and `test_payload_replay.py`. |

### P2 — Post-Integration Roadmap

| ID | Area | Finding & Exact Source Reference | Measurable Acceptance Criteria |
|---|---|---|---|
| **P2-1** | 4, 5 | **Multi-chip RX coverage gaps (nRF24 1M/2M native & XN297-1M timing/controls, A7105 direct/raw, CYRF6936 SOP/DSSS).** `firmware/irx4_rx/hdrx.c:127-330`, `docs/beta/BETA_STATUS.md`, `host/passive/extra_stages.py`. | Prioritize per-chip milestones (Section 4 & 5 below) gated on hardware-validated CC2500/nRF24 baseline first. |
| **P2-2** | 1 | **GUI wiring for `hdng-tx-service/1`.** `docs/TX_OFFLINE_API.md` defines `assess`, `prepare_review`, `approve_review`, `simulate_reviewed`, but `app/hdng_app.py` only wires the RX follow-up route (`/api/followup`). | Add read-only TX assessment/review routes to `hdng_app.py` with explicit reviewer confirmation UI and zero browser-supplied binary paths. |
| **P2-3** | 7 | **`Hypotheses/4` calibration on non-SGF22 protocols.** `host/hypotheses/hyp.py:70` sets `CHANCE_MAX = 0.02` tuned to suppress XK2/V761 false positives on the F35 archive. | Validate `CHANCE_MAX` and structural-support thresholds against independent multi-protocol captures (Section 6) with target false-identification rate `0%`. |

---

## Detailed Findings Across the 8 Audit Areas

### 1. Actual Compatibility Between RX and TX Interfaces
- **Current state (`1b5f3615aad4`):** RX and TX now share the same tree and interoperate via three explicit boundaries:
  1. `hdng-rx-tx/1` (`host/tx/bridge.py`, `schema/hdng-rx-tx-1.schema.json`): Frozen `result.json` + `result.sha256` + capture hashes. Verified working on `20261218` replay (`bridge.handoff()` and `bridge.reviewed_profile()` pass, 1 raw coded-block match).
  2. `hdng-protocol-spec/1` (`host/tx/protocol_spec.py`, `schema/hdng-protocol-spec-1.schema.json`): Consumes frozen RX findings, contradictions, and `hyp.rank()` identification; emits `missing_information` with `hdng-acquisition-request/3` requests.
  3. `hdng-tx-service/1` (`host/tx/api.py`, `docs/TX_OFFLINE_API.md`): Exposes `assess`, `prepare_review`, `approve_review`, `simulate_reviewed` and `reassessment.property_dispositions`. Verified end-to-end with `followup.py` in `test_tx_followup_interop.py` and `test_followup_improvement.py`.
- **Concrete incompatibilities / seams:**
  - **Masked `corpus_gap` bug (P0-1):** `engine.py:994, 1034` mutates `evid` in place to append `A069` (`corpus_gap`) onto `fields`, `byte_roles`, and `control_fields`. On `codex/hopdiag-tx @ 8a18516`, this immediately crashed `bridge.handoff()` with `Rejected: incomplete evidence: fields`. Commit `79f46c4` (`bridge.py:97`) papered over it with a 3-finding exemption instead of fixing `engine.py`.
  - **Status mapping mismatch (P1-1):** `bridge.py:90` maps `DERIVED → "inferred"`, while `protocol_spec.py:83` and `docs/contract/RX_TX_INTERFACE.md` (C4) map `DERIVED → "measured"`.
  - **Mode & template lock-in (P1-4):** `bridge.py:69-71` accepts `mode == "replay"` only (blocking `irx4`, `mpmv2`, and `followup` sessions), and `_construct_profile()` (`bridge.py:135-190`) hardcodes the KF8XX neutral operational slice.

### 2. Proposed Instrument-Contract Reconciliation
- **Progress since `fee04ac`:** `docs/contract/INSTRUMENT_CONTRACT_RECONCILIATION.md` and `host/hdcoll/contract.py` implement an executable read-side projection from `hdng-session/1` into Grok's proposed `hdng-observation-envelope-v1.schema.json` (verified byte-identical SHA-256 `590f8b66...` and `c816eb6e...` against `research/hopdiag-independent-audit @ f240f090`).
- **Four documented deviations to ratify into v1.1 / v3.1 schemas:**
  1. **Add `"corpus_gap"` to envelope `outcome` enum** (currently mapped lossily to `"no_response"` at `contract.py:30-31, 95-100` — P1-2).
  2. **Add `"sim_device_us"` to `clock_domain_id`** (`contract.py:113`) — legitimate; simulator clock is neither STM32 nor CC2652 hardware time.
  3. **Add `"post_sync_bytes"` to `data_level`** (`contract.py:115`) — legitimate and more accurate than `raw_air_bits` for sync-matched `@raw` captures.
  4. **Keep per-operation `validation_level`** — `mpmv2` stays `live-unvalidated` through the Collections app path even where upstream bench ops were hardware-tested.
- **Remaining gap (P1-3):** Runtime code (`derive.py:202`, `followup.py:42-58`, `app/hdng_app.py`) still reads hardcoded Python dicts and v1/v2 JSON files rather than generated `hdng-instrument-caps/3` descriptors, and `test_contract_envelope.py` skips when `jsonschema` is absent.

### 3. Preserving Distinctions Among Corpus Gaps, Empty Captures, and Instrument Limitations
- **Where distinctions are preserved well:**
  - `host/hdcoll/followup.py:42-58, 143-170` (`followup-plan/2`) cleanly separates `refused` (instrument/mode cannot execute, e.g., `rx_protocol_decode` or 2 Mbit/s on MPM-v2), `abstained` (physically unobservable by passive RX, e.g., `duplicates` re-arm window or `failsafe` receiver behavior, or missing prerequisite rate/sync), and `actions`.
  - `host/tx/protocol_spec.py` (`reassessment.property_dispositions`) separates acquisition execution/data receipt from property resolution.
  - `host/passive/engine.py:1685` counts `corpus_gaps` separately in `effort`.
- **Where distinctions are still conflated or broken:**
  1. **`engine.py:994, 1034` (P0-1):** Appends a `corpus_gap` capture (`A069`) into positive `evidence` arrays of `fields`, `byte_roles`, and `control_fields`.
  2. **`contract.py:30-31, 95-100` (P1-2):** Projects `corpus_gap` to `outcome: "no_response"`, erasing the boundary between "corpus lacked this step" and "instrument timed out / did not respond."
  3. **`hdng-rx-tx/1` (`bridge.py:90`):** Flattens `UNRESOLVED`, missing findings, and uncaptured properties into a single `status: "unknown"` without preserving whether the cause was a corpus gap, an empty capture, or an instrument limitation.

### 4. Remaining Obstacles to Automatic Discovery Across All Four IRX4 Chips
*(Excluding settled `do_version`/bootloader/flashing findings.)*

| Chip | Current RX State (`1b5f3615aad4`) | Concrete Remaining Firmware / Host / RF-Physics Obstacles |
|---|---|---|
| **CC2500** | Primary blind-discovery workhorse (`hdrx.c:177-263`): energy survey, 250k/1M/2M GFSK `rxraw`, sync-matched captures | (1) **Polled SPI FIFO + USB serial blocking** limits burst re-arm time, preventing observation of intra-dwell duplicate packets (`followup.py:52-54`); (2) **Fixed 1 MHz channel grid** (`hdrx.c:438`: `chplan fixed 2400000000 1000000`) misses fractional-MHz / sub-MHz channel plans (e.g., FrSky/Futaba offsets); (3) **2 Mbit/s** remains energy-only in host blind discovery (`BETA_STATUS.md`); (4) **Live-unvalidated** on physical IRX4. |
| **nRF24L01** | Energy survey + `rxraw` at 250k/1M/2M (`hdrx.c:127-176`); host decodes XN297 250k & 1M payloads | (1) **XN297 at 1 Mbit/s:** hop order, timing, and control bytes not yet derived in host engine (`BETA_STATUS.md`); (2) **Native nRF24 (ESB / ShockBurst) at 1M & 2M:** energy-only — nRF24 hardware requires known 3–5 B pipe address unless put in 2-byte preamble/promiscuous trick mode; (3) **32-byte FIFO cap** truncates longer raw captures. |
| **A7105** | Energy survey + limited `rxraw` check (`hdrx.c:264-322`, `extra_stages.py`) | (1) **Board routing blocks direct/bitstream mode** (`BETA_STATUS.md`, `Pins.h`): STM32 IRX4 only routes CS + SPI, while `A7105_SetTxRxMode` uses GIO1/GIO2 for RF switch control; (2) **4-byte hardware ID register** (`A7105_WriteID`) prevents blind sync discovery without known IDs or CC2500 cross-chip assist; (3) **Unexplained 2/167 check-pass regression** after RX-only step in simulated world (`BETA_STATUS.md`). |
| **CYRF6936** | **Energy survey only** (`hdrx.c:323`, `BETA_STATUS.md`) | (1) **DSSS / PN-code modulation (DSM2/DSMX/Devo/WK2x01):** CC2500/nRF24 cannot demodulate CYRF DSSS; (2) **SOP (Start-of-Packet) 8-byte code + 16-byte Data Code** must be configured before the CYRF6936 RX state machine will trigger (`hdrx.c` implements no SOP/data-code scan or packet RX); (3) **Live-unvalidated** on physical IRX4. |

### 5. Existing Open-Source Implementations Addressing Area 4 Obstacles
All repositories, commits, files, and symbols below were verified locally:

| Obstacle (Area 4) | Verified Open-Source Implementation | Exact File & Symbol(s) | Applicability to HOPDIAG-NG |
|---|---|---|---|
| **CC2500 non-blocking USB + high-rate ring buffer** | `avgbob/RC-Protocol-Lab` (`hopdiag/3.4.1`) | `hopdiag/3.4.1/Multiprotocol/F35_hopdiag_core.h` | Porting the non-blocking USB ring-buffer / decoupled SPI polling pattern reduces blind capture re-arm dead time. |
| **nRF24L01 / XN297 promiscuous & auto-bitrate sniffing** | `pascallanger/DIY-Multiprotocol-TX-Module` (`a4c78ca12124`) | `Multiprotocol/XN297Dump_nrf24l01.ino` (`XN297Dump_RF_init`, `XN297Dump_process_packet`, `XN297Dump_callback`), `Multiprotocol/NRF24l01_SPI.ino` (`NRF24L01_SetBitrate`, `NRF24L01_ReadReg`) | Reference register sequences for 2-byte preamble promiscuous RX (`0x55/0xAA`), 250k/1M/2M bitrate switching, and XN297/XN297L/Enhanced descrambling (using the already-validated #1233 AUTO fix). |
| **CYRF6936 SOP-code / data-code / CRC-seed RX** | `pascallanger/DIY-Multiprotocol-TX-Module` (`a4c78ca12124`) & `raphaelcoeffic/mpmv2` (`374a1d4efae6`) | `Multiprotocol/CYRF6936_SPI.ino` (`CYRF_ConfigSOPCode`, `CYRF_ConfigDataCode`, `CYRF_ConfigCRCSeed`, `CYRF_ReadDataPacketLen`, `CYRF_FindBestChannels`); `src/mpm/multi/cyrf6936.c` (`frame_cyrf_rx_alt`, `frame_cyrf_rx_is_alt`, `frame_cyrf_rx_count`) | Provides verified register setup for receive-only SOP/data-code bank probing (DSM/Devo/WK2x01/J6Pro known SOP tables) and dual-code RX framing without TX. |
| **A7105 register-level RX & ID/channel handling** | `pascallanger/DIY-Multiprotocol-TX-Module` (`a4c78ca12124`) & `raphaelcoeffic/mpmv2` (`374a1d4efae6`) | `Multiprotocol/A7105_SPI.ino` (`A7105_Init`, `A7105_WriteID`, `A7105_ReadData`, `A7105_AdjustLOBaseFreq`); `src/mpm/multi/a7105.c`, `src/mpm/upstream/AFHDS2A_Rx_a7105.c` | Enables receive-only A7105 ID-list probing (FlySky/AFHDS2A/Hubsan/Hisky) and 500 kHz channel-step tuning without requiring GIO direct mode. |
| **CC2500 fractional-MHz & RX bandwidth tables** | `raphaelcoeffic/mpmv2` (`374a1d4efae6`) | `src/mpm/multi/cc2500.c` (RX bandwidth codes, FrSky/Futaba/TFHSS PHY tables), `src/mpm/upstream/TFHSS_cc2500.c`, `src/mpm/upstream/FrSky_ACCESS_cc2500.c` | Supplies verified CC2500 `FREQ2/1/0` and `MDMCFG4` tables to lift the fixed 1 MHz `chplan` limitation in `hdrx.c:438`. |

### 6. Independent Acceptance Fixtures (Not Yet Influencing Engine Development)
- **Leakage / circular-validation audit:**
  - **Already contaminated (do NOT claim as independent):** All 52 items in `corpus/REAL_CAPTURE_MANIFEST.json` (17 upstream XN297Dump files, 31 issue #1196 archive members, Dec 13 excerpt, 4 `hdng` fixtures, 18 Dec acceptance replay) AND all `sim/demo_worlds.py` / earlier held-out worlds. Both `tools/eval_identification.py:10` and `docs/beta/BETA_STATUS.md` explicitly confirm these were inspected during rule design.
- **Candidate genuinely independent held-out fixtures:**
  1. **Unindexed raw ZBDongle-P captures** already present in the attached MPM-v2 archive (`Capture_20261218_095053.txt`, `F35_capture.txt`, and remaining unindexed bench logs) — never indexed into `REAL_CAPTURE_MANIFEST.json` or used to tune `Hypotheses/4`.
  2. **Fresh third-party XN297Dump / DeviationTX / MultiProtocol issue captures** from protocols *present* in `protocol_db` (e.g., Bayang, SymaX, MJXq, Hubsan, FrSky D8/D16, FlySky AFHDS2A) and *absent* from `protocol_db` (to test abstention), hashed and sealed in a write-once `acceptance_holdout/` manifest before any engine run.
  3. **Adversarial synthetic fixtures generated by an independent script** (not authored alongside `engine.py` or `hyp.py`): e.g., dual-sync links with random unknown CRC polynomials, colliding channel tables with non-matching packet periods, and truncated/empty captures.
- **Integrated RX + TX Acceptance Harness Protocol:**
  1. Freeze holdout fixtures with SHA-256 manifest before running any code.
  2. Run RX discovery / import in blind mode → freeze `result.json` + `result.sha256`.
  3. Run `hyp.rank()` → assert **0 false positive protocol names** (unknowns MUST abstain; known protocols named only with structural support).
  4. Run `hdng-tx-service/1` `assess()` → assert every missing property either generates a valid `hdng-acquisition-request/3` or an explicit RX refusal/abstention; assert `armed: false`, `hardware_tx_enabled: false`, and no candidate generated when required evidence is unresolved or contradicted.
  5. For supported replay fixtures, run `prepare_review()` → `approve_review()` → `simulate_reviewed()` against compiled `sim/unit_host` and verify bit-exact coded-block agreement against raw captures.

### 7. Positive Protocol Identification Versus Abstention
- **`Hypotheses/4` (`ea0ea11`, `host/hypotheses/hyp.py:67-71, 149-153, 224-260`):**
  - Requires at least one `STRUCTURAL` feature (`check`, `whitening`, `fec`, `sync_word`, `packet_period_us`, `bind_channels`) to name a protocol; coarse features (`bitrate`, `framing_family`, `rf_chip`, `frame_bytes`) and `payload_bytes` / `channels` alone can never name a protocol.
  - For imported payload dumps, `imports/flow.py` derives `packet_period_candidate` (shortest recurring interval), which supports a protocol **only** when corroborated by an improbable channel-table match (`(n/84)^k <= 0.02`), and remains neutral on mismatch.
  - **Empirical result on 52-item corpus (`tools/eval_identification.py`):** `4` correct (`SGF22`), `0` incorrect, `48` abstained. (Without the `0.02` corroboration gate, the same rule produced 33 false identifications of `XK2`/`V761` on the F35 archive.)
  - **Permanent `UNKNOWN` alternative:** Always retained and never eliminated; `hyp.py` emits no probabilities or confidence percentages.
- **TX-handoff gating:**
  - `host/tx/bridge.py` deliberately ignores `hypotheses.json` (verified by mutation test in `test_rx_tx_bridge.py:118-124`) — an abstained or spoofed hypothesis cannot trigger a TX profile.
  - `host/tx/protocol_spec.py:160-167` embeds `hyp.rank()` under `identification` (preserving `abstain` and `unknown_alternative`), requires explicit caller-selected `selected_profile`, and blocks candidate emission whenever any required observation is `unresolved` or `contradicted`.
- **Remaining risk (P0-4, P2-3):** The `CHANCE_MAX = 0.02` threshold and `tool-interval` corroboration rule were tuned directly on the 52-item corpus and have **zero independent held-out validation**.

### 8. Development Drift and Duplicated Implementations
- **Branch convergence status:**
  - `origin/research/hopdiag-ng-irx4-beta @ 1b5f3615aad4` has **already merged** both `origin/codex/hopdiag-corpus @ 3ad89dc275e3` (`c899c9c`) and `origin/codex/hopdiag-tx @ 79f46c49b0a6` (`040a852`). Zero commits exist on `codex/hopdiag-tx` or `codex/hopdiag-corpus` that are not in `1b5f3615aad4`.
  - However, `origin/codex/hopdiag-tx @ 79f46c49b0a6` now trails `1b5f3615aad4` by **22 files** (all corpus files + `followup.py` v2 + `Hypotheses/4` + `test_followup_improvement.py`), risking fresh divergence if TX work continues on `79f46c49b0a6` without fast-forwarding.
- **Duplicated logic & stale docs remaining at `1b5f3615aad4`:**
  1. **Capability tables duplicated 4 ways:** `host/instruments/caps/mpmv2-bench-zbdongle-p.json` (v1), IRX4 caps (v2), `docs/contract/proposed_grok_f642a18/examples/*.caps-v3.example.json` (v3 examples), plus hardcoded Python dicts in `host/hdcoll/derive.py:202` (`FEASIBLE`), `host/hdcoll/followup.py:42-58` (`PROPERTIES`), and `app/hdng_app.py`.
  2. **Status-mapping logic duplicated & diverged:** `host/tx/bridge.py:90` vs `host/tx/protocol_spec.py:83` (P1-1).
  3. **Two overlapping TX contract schemas:** `schema/hdng-rx-tx-1.schema.json` and `schema/hdng-protocol-spec-1.schema.json` carry overlapping `observations`/`captures`/`source` structures with subtly different enums (`unknown` vs `unresolved`).
  4. **Stale documentation:** `hopdiag-ng/STATUS.md:3` still declares `0.2.0-candidate` (vs `0.3.2-candidate` in `docs/beta/BETA_STATUS.md`); `hopdiag-ng/docs/TX_HANDOFF.md:6` still cites merge-base `6d128e8a8aac9d23003c4acaa7cbead9106e8d2b`.
  5. **Git-coupled tests:** `host/tests/test_historical_tx_assessment.py:19` and `host/tests/test_payload_replay.py:77` invoke `git show`, breaking standalone packaged test execution.
