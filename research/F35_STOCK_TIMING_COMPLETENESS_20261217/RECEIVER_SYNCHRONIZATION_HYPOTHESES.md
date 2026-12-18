# Receiver Synchronization Hypotheses — Quantitative Constraint Analysis

**Question:** Could the SAYZON F35 receiver's recovery timing depend on anything besides elapsed silence since the last accepted packet?
**Primary valid data:** HOPDIAG 3.4.1 valid blackout trials `E1` (n = 3) + `E2` (n = 27, 0 TX timeouts, 27/27 valid, all resuming at slot 0 on `08 00 92` cycle `24 -> 39 -> 55 -> 71`), plus `F35_V11_V13_RECOVERY_REANALYSIS_20261217/` (415 clean non-anchor retain-one trials + natural anchor migrations).
**Explicitly excluded:** HOPDIAG 3.4 `exp4` frozen-blackout trials (`exp4_interruptions_08_00_92.csv`, 9/12 frozen trials invalid due to MCU sleep/TX-timeout bug fixed in 3.4.1 E1) and HOPDIAG 3.3 64 ms trials. **None of those invalid trials are used as quantitative confirmation.**
**Generator:** `scripts/analyze_stock_timing.py` -> `data/receiver_sync_e1_e2_analysis.json`.

---

## 1. Valid HOPDIAG 3.4.1 E1 + E2 Empirical Constraints `[Measured]`

Across all 30 valid blackout trials (`E1`: 3 x 40 ms frozen; `E2`: 18 frozen across 24–95 ms + 9 advancing across 32, 64, 95 ms):

| Receiver Recovery Step (`rx_step`) | Valid Trials (n) | Min Total Silence (ms) | Median Total Silence (ms) | Max Total Silence (ms) | Consistent Receiver Window |
|---|---:|---:|---:|---:|---|
| **Step 1** (+1 channel in cycle) | 14 | 51.61 | 67.79 | 107.43 | Enters step 1 at T_loss ≈ 40–44 ms |
| **Step 2** (+2 channels in cycle) | 12 | 91.61 | 115.29 | 167.22 | Enters step 2 at T_loss + T_dwell ≈ 80–86 ms |
| **Step 3** (+3 channels in cycle) | 4 | 138.95 | 146.75 | 150.58 | Enters step 3 at T_loss + 2*T_dwell ≈ 120–128 ms |

- **E2a (silence duration vs. step):** Kendall tau = 0.569, one-sided permutation p = 0.00025, Holm p = 0.0005 `[Measured]`.
- **E2b (frozen vs. advancing TX sequence & PID at matched 32, 64, 95 ms durations):** T = 0.333 steps, two-sided p = 1.0, Holm p = 1.0 (identical step lists at 32 ms [1,1,1] vs. [1,1,1] and 95 ms [2,3,3] vs. [2,3,3]; 64 ms [2,2,2] vs. [2,1,2]) `[Measured]`.

---

## 2. Evaluation of All 7 Competing Receiver Synchronization Mechanisms

| # | Competing Mechanism | Verdict | Quantitative Evidence & Constraints |
|---|---|---|---|
| **1** | **Fixed timeout (T_loss) followed by fixed-duration channel scanning (T_dwell)** | **STRONGLY SUPPORTED** `[Measured / Derived]` | Explains E2a (p = 0.0005), E2b (p = 1.0), all 30 E1/E2 step-vs-silence ranges, AND predicts the 4 held-out direct V11-vs-V13 identities in `e66781c7` with **3.14 ms** step-median MAE (T_loss ≈ 40–44 ms, T_dwell ≈ 40–42 ms). Also matches every cell median in the 3x3 (rx_step, tx_pos) comb grid to 0.0 ms when re-indexed to `last_anc_tx`. |
| **2** | **Free-running receiver timer** (independent of last packet arrival) | **REFUTED** `[Measured]` | If the receiver timer were free-running rather than reset on each accepted packet, recovery latency in retain-one trials would NOT lock to `last_anc_tx` on exact TX comb lines, and matched-anchor E2 trials at 32 ms would not deterministically yield step 1 across all 6/6 trials. |
| **3** | **Packet-driven synchronization with timeout fallback** | **PARTIALLY CONSISTENT — SINGLE-ANCHOR STEADY STATE** `[Measured]` | In steady state, the receiver stays parked on **one anchor channel** as long as packets arrive within T_loss (confirmed by 100% single-channel steady-state replies in both HOPDIAG and `792be49b` D2). It does *not* hop on every packet; it only advances on the timeout fallback (T_loss). |
| **4** | **Sequence- or PID-derived hop phase** | **REFUTED** `[Measured]` | Directly tested and falsified by **E2b** (frozen vs. advancing TX sequence/PID at 32, 64, 95 ms: p = 1.0, identical step distributions). Also falsified by retain-one trials where RX steps strictly in its own cyclic order regardless of TX permutation. |
| **5** | **Phase corrections after successful packet reception** | **UNNECESSARY & UNSUPPORTED** `[Derived]` | Resetting a simple countdown timer to T_loss on each accepted packet already accounts for 100% of steady-state anchoring and recovery comb lock. No predictive PLL tracking of TX tour period is observed; if RX tracked TX tour 31.8 ms to synchronize hops, it would hop every ~8 ms instead of parking on one channel for 40–44 ms. |
| **6** | **Different initial-loss (T_loss) and subsequent-scan (T_dwell) constants** | **SUPPORTED / COMPATIBLE** `[Derived]` | Both `e66781c7` (T_loss = 42.0 ms, T_dwell = 41.0 ms) and `F35_V11_V13_RECOVERY_REANALYSIS_20261217` (T_loss ≈ 40–44 ms, T_dwell ≈ 39.7–42 ms) show T_loss and T_dwell are very close (~40–44 ms vs. ~40–42 ms), possibly identical (~41–42 ms) or differing by 1–3 ms. Either way, both exceed T_tour ≈ 31.8 ms by ~8–12 ms. |
| **7** | **Multiple receiver operating states** (bound-idle, activated, post-recovery) | **PARTIALLY CONSTRAINED** `[Measured]` | HOPDIAG 3.4.1 proved telemetry replies occur **before** any throttle activation (297–330 replies in 6 s), ruling out a telemetry-silent bound-idle state. However, servo/control acceptance was not measured, and the rare 929 ms tail outage on `08 00 B1 DESC` (`e66781c7`) leaves room for occasional deep-fade or multi-cycle scan excursions without requiring a hidden synchronization state. |

---

## 3. Cross-Protocol Historical Context

Across SGF22, J20, T28, and CX-10 captures (`STOCK_TIMING_RECONSTRUCTION.md` §3), none of these low-cost XN297 protocols carry an explicit hop-index or timer-sync field in their control payloads. Parking on a single channel until an elapsed-silence watchdog expires and then stepping slowly (T_dwell > T_tour) through the 4-channel hop table is the simplest, lowest-RAM firmware state machine for an 8-bit toy-aircraft MCU. It guarantees eventual reacquisition for **any** transmitter traversal order, at the cost of a small deterministic comb-alignment penalty when T_dwell > T_tour and the TX co-rotates with the RX scan order.
