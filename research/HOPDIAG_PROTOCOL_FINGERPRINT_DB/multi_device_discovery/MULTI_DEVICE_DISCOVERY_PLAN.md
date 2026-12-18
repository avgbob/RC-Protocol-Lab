# Multi-Device Passive Protocol Discovery Plan

**Repository:** `avgbob/RC-Protocol-Lab`  
**Branch:** `research/hopdiag-protocol-fingerprint-db`  
**Baseline Commit:** `4eb1dee8f3a7d51c6a3d2f3471017d6a8e5e8dc6`  
**Status:** Preregistered BEFORE inspecting any multi-device captures (`TX2-TX4`, `RX2-RX4`)  
**Hardware:** Existing Sonoff ZBDongle-P (CC2652P) running unchanged `mpmv2` bench firmware; stock transmitters `TX1-TX4` and stock two-motor differential-thrust aircraft `RX1-RX4`  
**Acquisition Mode:** Strictly receive-only passive RF capture (`rxraw 40 75`, `preset nrf250k`, `sync cfcfcfcf`)

---

## 1. Purpose and Epistemic Discipline

Single-unit reverse engineering (`N = 1` transmitter/receiver pair) inevitably confounds **universal protocol rules** with **unit-specific constants**, **pairing-specific state**, and **hardware/firmware revisions**. With four identical workshop sets (`TX1-TX4`, `RX1-RX4`), this campaign establishes a minimal, adaptive, passive workflow that separates these scopes without running an exhaustive `4 x 4 = 16` pairing matrix.

Every claim in this campaign follows strict epistemic tagging:
- **`MEASURED`**: Directly observed in decoded RF logs or verified hardware outputs.
- **`DERIVED`**: Deterministic mathematical consequence of `MEASURED` data (e.g., CRC validation, Rayleigh vector length, Shannon EIG).
- **`INFERRED`**: Mechanistic interpretation supported by evidence but not directly instrumented (e.g., RX listening on CH50 during its CH51 silent window).
- **`UNRESOLVED`**: Multiple competing hypotheses remain consistent with current evidence (e.g., Mode B timing origin, environmental interference source prior to router ON/OFF/ON control).

### Reused Baseline Evidence (Unit 1: `TX1` / `RX1`)
Prior validated captures on `TX1`/`RX1` (commits `aee91b33`, `15b03bc3`, `4eb1dee8`) establish the `N = 1` reference anchor and are reused rather than redundantly re-captured:

| Property | Unit 1 Value | Status |
|---|---|---|
| PHY & Framing | 250 kbps 2-GFSK, preamble `AA`, 5-byte sync `E6E7E7E7E7` (captured via `sync cfcfcfcf` 1-bit early), 30 coded bytes (15 B plaintext), K=3 `(7,5)` FEC, 4x4 bit interleaver, bit-reversed TI PN9 | `MEASURED` |
| TX Outer / Inner CRC | Outer `CRC-16/CCITT` (`0x1021`, init `0xFFFF`) over `E6E7E7E7E7 + pt[0..12]`; Inner `CRC-16/MODBUS` (`0xA001`, init `0xFFFF`) over `pt[5..11]` stored in `pt[1]=HI`, `pt[12]=LO` | `MEASURED` |
| RX Beacon CRC | Outer `CRC-16/CCITT` only (`0x3EA0` on RX1); **no inner MODBUS CRC** | `MEASURED` |
| `TX1` Identity | `22E456` (`pt[2..4]` in bind frames) | `MEASURED` |
| `RX1` Identity | `63E1E7` (`pt[3..5]` in `BIND_ACK_RX`: `20CADE63E1E7D30000000000003EA0`) | `MEASURED` |
| Operational ID (`TX1+RX1`) | `85C53D` = bytewise `(22E456 + 63E1E7) mod 256` (two dropped carries) | `MEASURED` / `DERIVED` |
| Advertised 4-Channel Table | `[52, 55, 77, 81]` (`pt[5..8] = 34 37 4D 51`) | `MEASURED` |
| Split-Frequency Bind | TX bind continuous on **CH50 (2450 MHz)**; RX beacon continuous on **CH51 (2451 MHz)** (`+1 MHz` split, 31 dB separation) | `MEASURED` |
| Primary Operational Channel | **CH52 (2452 MHz)** continuous; secondary channels CH55/CH77/CH81 and off-table CH63 showed gated bleed-through | `MEASURED` |
| Nominal Unit 1 Timings | TX bind `5,359 us` (single 36 B frame); RX beacon `6,386 us` (single 36 B frame) inside `109.665 ms` 17-slot superframe (`~38,765 us` silent gap); Operational `5,003-5,010 us` with back-to-back `1,312 us` duplicate pairs | `MEASURED` |
| Mode A / Mode B & Active Hopping | Mode B origin and whether advertised secondary channels are ever actively hopped remain open | `UNRESOLVED` |

---

## 2. Safety and Bench Hardware Rules

1. **Propellers Physically Removed:** Before any aircraft battery is connected on the bench, **all propellers must be physically removed** from `RX1-RX4`. Powering an aircraft with props installed during bench captures is strictly prohibited.
2. **Receive-Only Passive Acquisition:** Only the original stock transmitters and stock aircraft transmit. The Sonoff CC2652P dongle runs existing `mpmv2` bench firmware in passive `rxraw 40 75` receive mode—zero firmware modifications, zero active TX injection.
3. **Physical Labeling:** Apply masking tape labels `TX1`, `TX2`, `TX3`, `TX4` and `RX1`, `RX2`, `RX3`, `RX4` before Phase 1. Keep `TX4`/`RX4` physically sealed in a separate labeled bag/box until Phase 5 prediction freeze is committed.
4. **Fixed Capture Geometry:** Mark a fixed bench jig (e.g., tape outline for the Sonoff USB extension antenna and a target pad ~30 cm away for the active DUT) so true-channel RSSI stays repeatable (`-28` to `-45 dBm`) and relative off-channel attenuation (`Delta RSSI`) remains valid across sweeps.
5. **Single Active Set Rule:** Only the explicitly specified device(s) for the current experiment may be powered on; all other TXs and RXs must have batteries disconnected or power switches OFF.

---

## 3. Campaign Objectives (1 through 7)

### Objective 1 — Transmitter Identity (`TX_ID`)
- **Questions:** Does each physical transmitter (`TX1-TX3`, held-out `TX4`) have a unique 24-bit ID in bind `pt[2..4]`? Is it invariant across power cycles/restarts? Do IDs exhibit structural or manufacturing-lot patterns (shared MSB/OUI prefix, sequential stride, low-entropy byte domains, checksum relationship)?
- **Tests:** `E4_TX2_SOLO`, `E5_TX3_SOLO`, `E6_TX2_RESTART`, held-out `E10_HELDOUT_TX4_RX4`.

### Objective 2 — Receiver Identity (`RX_ID`)
- **Questions:** Does each physical aircraft (`RX1-RX3`, held-out `RX4`) broadcast a unique 24-bit ID in `BIND_ACK_RX` `pt[3..5]`? Is it invariant across power cycles? Do IDs share manufacturing-lot patterns?
- **Tests:** `E1_RX2_SOLO`, `E2_RX3_SOLO`, `E3_RX2_POWERCYCLE`, held-out `E10_HELDOUT_TX4_RX4`.

### Objective 3 — Operational Identity (`OP_ID`)
- **Questions:** Does `op_id[i] = (tx_id[i] + rx_id[i]) mod 256` hold across independent pairings?
- **Competing Mathematical Explanations Evaluated Automatically:**
  1. **Bytewise mod-256 addition** (`H_OPID_BYTEWISE_ADD`): `op[i] = (tx[i] + rx[i]) & 0xFF`.
  2. **24-bit carry-propagating / masked addition variants** (`H_OPID_CARRY24_VARIANT`): plain BE (`0x22E456 + 0x63E1E7 = 0x86C63D`) and LE (`85C53E`) carry-24 are already falsified by Unit 1, retained only as a low-prior check for masked/permuted carry.
  3. **TX-only derived** (`H_OPID_TX_ONLY_DERIVED`): `op_id = f(TX_ID)`, invariant when `TX2` pairs with `RX2` vs `RX3`.
  4. **RX-only derived** (`H_OPID_RX_ONLY_DERIVED`): `op_id = g(RX_ID)`, invariant when `RX3` pairs with `TX3` vs `TX2`.
  5. **Deterministic non-additive hash / XOR+offset / LUT** (`H_OPID_NONLINEAR_HASH_OR_LUT`): consistent across repeated binds of the same pair, fails bytewise addition on new pairs.
  6. **Session-random per bind** (`H_OPID_RANDOM_PER_BIND`): changes when the exact same `(TX, RX)` pair re-binds.
- **Distinguishing Observations:** Factory pairs `E7` (`TX2xRX2`) and `E8` (`TX3xRX3`) test out-of-sample bytewise addition; cross-pair `E9` (`TX2xRX3`) decisively separates `TX_ONLY`, `RX_ONLY`, `BYTEWISE_ADD`, and `NONLINEAR_HASH`; conditional `C2_REBIND_REPEAT` separates `RANDOM_PER_BIND` from deterministic non-additive functions.

### Objective 4 — Frequency Selection & Split-Frequency Binding
- **Questions:**
  - Is the advertised 4-channel table `pt[5..8]` universal (`[52,55,77,81]`), TX-specific, RX-specific, or pairing-specific?
  - Does the primary operational channel vary across units, and does it always equal `ch_table[0]`?
  - Does channel selection correlate with `TX_ID` or `RX_ID` (e.g., modulo/hash mapping)?
  - Is split-frequency binding (`TX=CH50`, `RX=CH51`, `+1 MHz`) universal?
- **Strict Non-Assumption:** Advertised frequencies in `pt[5..8]` are **never assumed** to represent active round-robin hopping. Every candidate operational channel must pass multi-metric channel confidence verification (Section 4).

### Objective 5 — Binding Behavior & State Transitions
- **Questions:** How do factory pairing, fresh pairing, retained pairing, and normal stock-TX cross-pairing behave? Does startup differ between previously paired and unpaired units? Do paired RXs still emit autonomous `CH51` beacons? Do paired TXs boot into `BIND_UNPAIRED` (`EDEDED`), `BIND_PAIRED` (`RX_ID`), or direct operational control?
- **Epistemic Boundary:** Record both autonomous RX beacons and TX bind packets independently. Separate **observed state transitions** (e.g., `BIND_ACK_RX` stops on `CH51` / `BIND_PAIRED` ceases on `CH50` / `OP_*` starts on `CH_op0`) from **inferred handshake requirements** (e.g., exact RX listen-window timing or confirmation count).

### Objective 6 — Timing & Oscillator Variation
- **Questions:** Compare across `TX1-TX4` and `RX1-RX4`:
  - TX bind period (`~5,359 us`)
  - RX beacon short interval (`~6,386 us`)
  - RX superframe period (`~109.665 ms`, 17 slots) and silent gap (`~38,765 us`)
  - Operational slot period (`~5,003-5,010 us`) and duplicate-pair spacing (`~1,312 us`)
- **Oscillator vs Protocol Separation Criteria:**
  - Crystal oscillator tolerance: `<= +/-500 ppm` (`+/-0.05%`, e.g., `+/-2.5 us` on a `5,000 us` slot).
  - Uncalibrated ceramic/RC oscillator tolerance: `<= +/-1.5%` (`+/-75 us` on a `5,000 us` slot), with **proportional scaling** across all intervals emitted by the same MCU (e.g., RX short interval and RX superframe shift by the same ppm ratio).
  - Genuine protocol difference: `> 2.0%` deviation, non-proportional scaling (e.g., different superframe slot count `!= 17`), or structural change (absent duplicate tail).

### Objective 7 — Packet Encoding & Hardware/Firmware Revision Screening
- **Questions:** Verify FEC, 4x4 interleaving, TI PN9 whitening, sync `E6E7E7E7E7`, 15-byte layout, header `pt[0]=0x20`, and dual-CRC (TX) / outer-CRC-only (RX) rules across every unit.
- **Revision Screening:** Never assume visually identical workshop units share identical internal silicon or firmware. Any unit showing `< 95%` zero-error decode on its peak-RSSI channel, unexpected `pt[0]` header, inner-CRC failure on TX frames, or altered payload length immediately triggers a `revision_specific` flag and conditional branch `C1_WIDE_BIND_SCAN`.

---

## 4. Accounting for Previous Discovery Failures

All four prior lessons from `HOP_CHANNEL_VALIDATION_ANALYSIS.md`, `CUMULATIVE_RF_SCHEDULE_AND_PREDICTIONS.md`, `FRESH_BIND_VALIDATION_ANALYSIS.md`, and `CH51_AIRCRAFT_BIND_SWEEP_ANALYSIS.md` are built directly into the capture protocol and offline analyzer:

1. **Off-Channel CRC-Valid Packets Are Not Proof of Transmission:** Even 100+ outer-CRC-valid frames on a channel (e.g., off-table `CH63` or `±1 MHz` `CH50`/`CH52`) can be selectivity bleed-through gated by periodic interference.
2. **Multi-Metric Channel Confidence (Generalized — NO Hardcoded `102.4 ms`):**
   - **Relative RSSI (`Delta RSSI`):** Compare against the fixed-geometry peak channel for the same active transmitter/receiver (`true_tx_continuous` typically sits within `0..-6 dB` of peak; bleed-through sits `-20` to `-46 dB` down).
   - **Viterbi Error & Zero-Error Rate:** True continuous TX yields `>= 95%` zero-error decodes (at close bench range); bleed-through yields elevated Viterbi corrections (`<= 85%` zero-error).
   - **Negative-Control Channels:** Every sweep includes a known off-table / notch negative control (`CH49` — previously a `>44 dB` zero-packet notch relative to `CH51`, or `CH40` for operational sweeps) to monitor ambient RF floor and selectivity.
   - **Generalized Spectral Periodicity Scan (Rayleigh Periodogram):** Instead of testing only `102.4 ms`, the analyzer scans Rayleigh resultant length `R(T)` across a wide period grid (`20 ms` to `500 ms`, log/fine-spaced) to detect **any** environmental periodic gating (Wi-Fi beacon at `102.4 ms`, Bluetooth/BLE advertising, switching power supplies, etc.).
3. **Distinguishing RX `~109.7 ms` Superframe from Environmental Gating:**
   - The aircraft's `~109.7 ms` superframe occurs on the **true TX channel** (`CH51`): it has **high RSSI** (peak, `Delta RSSI = 0 dB`), **`>= 95%` zero-error decode rate**, **high duty cycle** (`~65%` active slots, `~35%` clean silent gap of `~38.8 ms`), and **low packet-arrival Rayleigh `R`** (`< 0.25` across all packet timestamps, whereas the *gap-onset* timestamps lock tightly at `R_gap > 0.90`).
   - Environmental gated bleed-through has **weak RSSI** (`Delta RSSI <= -20 dB`), **degraded zero-error rate**, **low duty cycle** (brief bursts separated by long silent intervals), and **high packet-arrival Rayleigh `R_pkt >= 0.70`** across all packet timestamps.
4. **Independent TX vs RX Treatment:** TX-originated packets (dual CRC, `pt[0]=0x20`, `pt[1]`/`pt[12]` MODBUS) and RX-originated packets (outer CRC only, `20 CA DE <RX_ID> D3 ...`) are always separated before computing RSSI, timing, or periodicity statistics.
5. **Hardware Limitations of Sonoff CC2652P + `mpmv2`:**
   - Single-channel fixed-tune receiver: cannot observe `CH50` and `CH51` simultaneously during a handshake; cross-channel turnaround latencies are bounded by sequential captures, not measured simultaneously.
   - `rxraw 40 75` AGC/re-arm behavior: strong continuous signals can produce `-101..-102 dBm` re-arm noise triggers (`~6,322 us`) that fail CRC and must be filtered before timing analysis; Mode B timing shifts remain `UNRESOLVED` until corroborated by an independent second receiver or RF envelope probe.

---

## 5. Essential vs Optional Experiments and Realistic Bench-Time Estimate

### Tier 1 — Essential Core Campaign (~28 minutes total bench time)
| Stage | Experiments | Power Cycles | Est. Bench Time |
|---|---|---:|---:|
| Setup, labeling, prop removal, fixed-geometry jig | — | 0 | 6.0 min |
| Phase 1: Solo RX Beacons (`RX2`, `RX3`, `RX2` power-cycle) | `E1`, `E2`, `E3` | 3 | 4.0 min |
| Phase 2: Solo TX Bind (`TX2`, `TX3`, `TX2` restart) | `E4`, `E5`, `E6` | 3 | 4.0 min |
| Phase 3: Factory Pairs (`TX2+RX2`, `TX3+RX3`) | `E7`, `E8` | 4 | 5.0 min |
| Phase 4: Minimal Cross-Pair (`TX2+RX3`) | `E9` | 2 | 3.5 min |
| *Offline Prediction Freeze Gate (no RF bench work)* | *`freeze-predictions` + git commit* | *0* | *(~3 min offline)* |
| Phase 5: Strictly Held-Out Validation (`TX4+RX4`) | `E10` | 2 | 4.0 min |
| Teardown & log SHA-256 verification | — | 0 | 1.5 min |
| **Total Essential Bench Time (Tier 1)** | **10 captures** | **14** | **28.0 min** |

### Conditional Branches (Run ONLY if triggered by `ADAPTIVE_EXPERIMENT_DECISION_TREE.md`)
- `C1_WIDE_BIND_SCAN` (4.0 min): Triggered if `CH50`/`CH51` fails `true_tx_continuous`.
- `C2_REBIND_REPEAT` (2.5 min): Triggered if `E9` `op_id` disagrees with bytewise addition.
- `C3_SECOND_CROSSPAIR_TX3_RX2` (3.0 min): Triggered if `TX2`/`TX3` had degenerate carry bytes or identical channel tables.
- `C4_RETAINED_PAIR_STARTUP` (3.0 min): Triggered if `E6`/`E7` shows direct operational boot without bind.

### Tier 2 — Optional Follow-Up Experiments (~13 minutes, separate session)
- `O1_ROUTER_ON_OFF_ON` (7.0 min): Fixed-geometry nearby mesh Wi-Fi router ON -> OFF -> ON control (preregistered in `CUMULATIVE_RF_SCHEDULE_AND_PREDICTIONS.md`).
- `O2_EXTENDED_OSC_DRIFT` (6.0 min): 60 s continuous operational captures on `TX1`, `TX2`, `TX3` for long-term ppm drift characterization.

---

## 6. Deliverables Index

| File | Role |
|---|---|
| `MULTI_DEVICE_DISCOVERY_PLAN.md` | Master campaign design, 7 objectives, failure-mode mitigations, time budget |
| `COMPETING_HYPOTHESES.csv` | 31 structured competing hypotheses across 8 domains (priors sum to 1.00/domain) |
| `MINIMUM_CAPTURE_SEQUENCE.md` | Exact step-by-step minimal capture sequence for `TX1-TX4` / `RX1-RX4` |
| `ADAPTIVE_EXPERIMENT_DECISION_TREE.md` | Deterministic, non-AI branching, stopping, and abstention rules |
| `EXPECTED_INFORMATION_GAIN.csv` | Exact Shannon EIG (bits) and EIG/min ranking consistent with `COMPETING_HYPOTHESES.csv` |
| `HELD_OUT_VALIDATION_PREREGISTRATION.md` | Prediction freeze protocol and pass/fail/abstain rubric for `TX4`/`RX4` |
| `MULTI_DEVICE_HOPDIAG_SPEC.md` | Protocol-agnostic HOPDIAG multi-device discovery specification |
| `OPERATOR_QUICK_START.md` | Printable bench checklist and PowerShell quick commands |
| `scripts/Invoke-MultiDeviceCapture.ps1` | Parameterized PowerShell passive capture driver for `mpm_bench_capture.py` |
| `scripts/Run-PhasePreset.ps1` | Phase-level PowerShell presets matching `MINIMUM_CAPTURE_SEQUENCE.md` |
| `tools/multi_device_analyzer.py` | Offline FEC/CRC decoder, generalized channel-confidence, OP_ID evaluator, decision-tree recommender, freeze/score CLI |
