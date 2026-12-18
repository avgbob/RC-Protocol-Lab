# Adaptive Experiment Decision Tree (Deterministic, Non-AI)

This decision tree is designed to run **deterministically inside HOPDIAG without an AI in the loop**. Every branch uses explicit quantitative thresholds computed by `multi_device_analyzer.py`.

---

## 1. Quantitative Classification Thresholds

### Generalized Channel Confidence (No Hardcoded `102.4 ms`)
For each captured channel segment `s` (separating TX-originated and RX-originated frames):
- Scan Rayleigh resultant length `R_pkt(T)` over a period grid `T in [20 ms, 500 ms]` (step `0.2 ms` coarse + `0.01 ms` fine refinement around top peaks). Let `R_max = max_T R_pkt(T)` and `T_peak = argmax_T R_pkt(T)`.
- Compute `zero_err_pct = 100 * (valid_0err / valid_total)`.
- Compute `delta_rssi_db = median_rssi(s) - max_median_rssi(same_sweep)`.
- For RX beacons, also detect silent gaps `> 2.5 * median_short_dt` (e.g., `> 16 ms`), compute `gap_duty_cycle`, and compute `R_gap(T_sf)` on gap-onset timestamps.

| Class | Deterministic Rule |
|---|---|
| `zero_packet_control` | `raw_packets == 0` and `valid_packets == 0` |
| `true_tx_continuous` | `valid_packets >= 50` AND `zero_err_pct >= 95.0` AND `delta_rssi_db >= -8.0` AND `R_max <= 0.30` (note: RX superframe keeps `R_pkt <= 0.30` even when `R_gap >= 0.85`) |
| `gated_off_channel_bleedthrough` | `valid_packets > 0` AND (`R_max >= 0.65` OR `delta_rssi_db <= -15.0` OR `zero_err_pct < 85.0`) |
| `ambiguous_insufficient` | Otherwise (e.g., `1 <= valid_packets < 50`, or conflicting RSSI/periodicity) -> triggers **ABSTAIN** or re-capture |

### Timing / Oscillator Separation
- `|delta_period_pct| <= 0.05%` (`500 ppm`): consistent with **crystal oscillator variation**.
- `0.05% < |delta_period_pct| <= 1.50%`: consistent with **ceramic/RC oscillator variation** if all intervals from that MCU scale proportionally within `+/-0.3%`.
- `|delta_period_pct| > 2.00%` OR superframe slot count `!= 17` OR duplicate-tail rate `< 50%` on continuous operational channel: **genuine protocol/revision difference**.

---

## 2. Deterministic Decision Flow

```mermaid
flowchart TD
    START([Start: Baseline TX1/RX1 Loaded]) --> P1[Run Phase 1: E1_RX2_SOLO, E2_RX3_SOLO, E3_RX2_POWERCYCLE]
    P1 --> G1{Both RX2 & RX3 true_tx_continuous on CH51 with outer-CRC-only >=95% 0-err?}
    G1 -- No --> C1A[Run C1_WIDE_BIND_SCAN on failing RX]
    C1A --> G1R{Valid CC2500 RX beacon found on shifted CH?}
    G1R -- No --> REV_RX[Flag H_ENC_SILENT_HW_FW_REVISION -> ABSTAIN on universal RX rules]
    G1R -- Yes --> P2
    G1 -- Yes --> P2[Run Phase 2: E4_TX2_SOLO, E5_TX3_SOLO, E6_TX2_RESTART]
    P2 --> G2{Both TX2 & TX3 true_tx_continuous on CH50 with dual-CRC >=95% 0-err?}
    G2 -- No --> C1B[Run C1_WIDE_BIND_SCAN on failing TX]
    C1B --> G2R{Valid dual-CRC TX bind found on shifted CH?}
    G2R -- No --> REV_TX[Flag H_ENC_SILENT_HW_FW_REVISION -> ABSTAIN on universal TX rules]
    G2R -- Yes --> P3
    G2 -- Yes --> G2B{Did E6 show direct operational TX without CH50 bind?}
    G2B -- Yes --> C4[Queue C4_RETAINED_PAIR_STARTUP]
    G2B -- No --> P3
    C4 --> P3[Run Phase 3: E7_PAIR_TX2_RX2, E8_PAIR_TX3_RX3]
    P3 --> G3{Both pairs enter true_tx_continuous operational control?}
    G3 -- No --> ABST_PAIR[Report INSUFFICIENT_EVIDENCE: bind did not complete in capture window]
    G3 -- Yes --> P4[Run Phase 4: E9_CROSSPAIR_TX2_RX3]
    P4 --> G4{Did TX2 successfully cross-pair with RX3?}
    G4 -- No --> LOCK[Support H_BIND_FACTORY_LOCKED -> STOP cross-pair track]
    G4 -- Yes --> G5{Does OP_ID match bytewise mod-256 on E7, E8, and E9?}
    G5 -- No --> C2[Run C2_REBIND_REPEAT on TX2+RX3]
    C2 --> G5R{Same OP_ID on repeat?}
    G5R -- Yes --> HASH[Support H_OPID_NONLINEAR_HASH_OR_LUT -> ABSTAIN on exact formula until N>=5]
    G5R -- No --> RAND[Support H_OPID_RANDOM_PER_BIND]
    G5 -- Yes --> G6{Carry-ambiguity or degenerate identical tables across TX2/TX3?}
    G6 -- Yes --> C3[Run C3_SECOND_CROSSPAIR_TX3_RX2]
    G6 -- No --> FREEZE[FREEZE predictions_tx4_rx4.json + SHA-256 + git commit]
    C3 --> FREEZE
    FREEZE --> P5[Run Phase 5: E10_HELDOUT_TX4_RX4]
    P5 --> SCORE[Score Held-Out Results -> STOP]
```

---

## 3. Explicit Stopping Rules

HOPDIAG terminates acquisition and emits `STOP_COMPLETE` when **all** of the following hold:
1. **Identity Stability Covered:** At least 3 distinct TXs (`TX1-TX3`) and 3 distinct RXs (`RX1-RX3`) decoded with `>= 50` valid frames each, plus `>= 1` restart/power-cycle stability check per role.
2. **Operational ID Discriminated:** At least 3 distinct `(TX, RX)` pairings including `>= 1` cross-pair (`E9`), with at least 2 byte-positions exercising `tx[i] + rx[i] >= 256` (carry-triggering), yielding a single surviving hypothesis with posterior `>= 0.95` (or explicit `ABSTAIN` after `C2`).
3. **Frequency Role & Split Bind Resolved:** Every primary operational and bind channel classified with `true_tx_continuous` + negative-control verification, and `FREQ_TABLE` scope (`universal` vs `tx_specific` vs `pairing_specific`) resolved with posterior `>= 0.90`.
4. **Held-Out Validation Scored:** `predictions_tx4_rx4.json` frozen prior to `E10` and scored against `TX4`/`RX4`.

**Early Stop (`STOP_REVISION_DETECTED`):** If any unit fails CC2500 FEC/CRC decoding on all scanned channels (`C1_WIDE_BIND_SCAN`) while showing strong raw RSSI (`> -55 dBm`), stop automatic rule generalization for that unit, classify it as `H_ENC_SILENT_HW_FW_REVISION`, and isolate it from the homogeneous population model.

---

## 4. Explicit Abstention Rules (`INSUFFICIENT_EVIDENCE`)

HOPDIAG **must abstain** (refusing to emit a `universal` or `derived` rule) whenever any of the following occur:
1. **Low Sample Count:** Fewer than `50` outer-CRC-valid packets in a required segment, or fewer than `3` distinct physical devices per role for a `universal` claim.
2. **Negative-Control Contamination:** Negative-control channel (`CH49`) shows `valid_packets > 0` with `delta_rssi_db > -15 dB` or `R_max < 0.50`, indicating uncalibrated geometry or unexpected on-channel traffic.
3. **Degenerate Arithmetic Coincidence:** Across all captured pairs, no byte position triggers `tx[i] + rx[i] >= 256` (cannot distinguish bytewise mod-256 from carry-24) -> report `ABSTAIN_CARRY_AMBIGUOUS` and request `C3`.
4. **Ambiguous Channel Confidence:** A candidate operational channel falls in `ambiguous_insufficient` (neither `true_tx_continuous` nor `gated_off_channel_bleedthrough`) -> report `ABSTAIN_CHANNEL_CONFIDENCE`.
5. **Unresolved Non-Additive OP_ID:** `E7/E8/E9` reject bytewise addition and `C2` confirms determinism -> report `INSUFFICIENT_EVIDENCE` for exact closed-form formula rather than overfitting a polynomial/LUT to `N=3` pairs.
