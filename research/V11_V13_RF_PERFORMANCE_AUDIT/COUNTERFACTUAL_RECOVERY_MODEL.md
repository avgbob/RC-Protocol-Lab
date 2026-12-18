# Counterfactual RF Recovery Timing Model (V11 vs. V13)

- **Reproducible simulation script:** `scripts/simulate_counterfactual_recovery.py`
- **Summary artifact:** `counterfactual_model_summary.json`
- **Strict labeling policy:** Every modeled or simulated metric in this document is explicitly marked **`[Simulated]`** or **`[Model]`** and is **never** presented as measured hardware performance.

---

## 1. Mechanistic Model Specification `[Model]`

The simulator models the exact slot-level transmitter and receiver state machines at `SLOT_MS = 3.97 ms` (`T_tour = 8 × 3.97 = 31.76 ms`):
- **Transmitter:** Cycles through any of the **6** cyclic 4-channel permutations starting from lowest frequency rank (`0_ASC_0123`, `1_0132`, `2_TABLE_0213`, `3_0231`, `4_REV_0312`, `5_DESC_0321`), transmitting each channel on 2 consecutive slots (`tx_perm[(slot // 2) % 4]`).
- **Interruption schedule:** Covers all **8** cut-start phases (`cut_phase ∈ {0..7}`), all **4** starting anchors, and all **4** retained/active channel subsets.
- **Receiver:** Tracks elapsed time `dt_ms` from its last accepted anchor control packet (`rx_zero_slot = last_anc_slot - 8 * missed_tours` to model receiver phase uncertainty / missed pre-cut packets):
  - Holds `anchor` while `dt_ms < T_loss`, where `T_loss ~ Normal(T_loss_mean, sigma_jitter)`.
  - Steps sequentially through its independently established 4-channel RX cycle `rx_cyc`, dwelling `T_dwell ~ Normal(T_dwell_mean, sigma_jitter)` per channel.
  - Accepts a transmitted packet on its currently tuned channel with channel-specific reception probability `p_eff ∈ [p_accept - 0.10, p_accept + 0.10]`.

---

## 2. Out-of-Sample Parameter Fit & Held-Out Validation

To prevent overfitting, parameters were grid-searched **only on the 4 non-direct identities** (`2F 00 3D`, `08 00 93`, `08 00 97`, `08 05 92`; `n = 203` clean non-anchor trials) and validated **out-of-sample on the 4 held-out direct V11-vs-V13 identities** (`08 00 B1`, `08 00 8E`, `08 00 92`, `09 00 91`; `n = 212` clean non-anchor trials):

- **Fitted parameters `[Model]` (training set only):** `T_loss_mean = 42.0 ms`, `T_dwell_mean = 41.0 ms`, `sigma_jitter = 2.5 ms`, `p_accept = 0.85`.
- **Training error `[Model]`:** `MAE_median = 0.44 ms`, `MAE_mean = 3.52 ms` across the `(rx_step, tx_pos)` cells.
- **Held-out out-of-sample validation (4 direct V11-vs-V13 identities, `t_from_last_anc_tx_ms`):**

| Held-Out Identity | Observed V13 / V11 Step-Balanced Median (ms) | `[Simulated]` V13 / V11 Step-Balanced Median (ms) | Observed Diff `V13 - V11` (ms) | **`[Simulated]` Diff `V13 - V11` (ms)** |
|---|---:|---:|---:|---:|
| `08 00 B1` (`DESC` vs `TABLE`) | 107.2 / 90.6 | 107.2 / 94.0 | `+16.6` | **`+13.2`** |
| `08 00 8E` (`ASC` vs `TABLE`) | 107.2 / 90.6 | 107.2 / 96.6 | `+16.6` | **`+10.6`** |
| `08 00 92` (`ASC` vs `TABLE`) | 107.2 / 94.0 | 107.2 / 95.3 | `+13.2` | **`+11.9`** |
| `09 00 91` (`ASC` vs `TABLE`) | 117.8 / 96.6 | 107.2 / 94.0 | `+21.2` | **`+13.2`** |
| **Pooled (4 held-out IDs)** | **109.9 / 93.0** | **107.2 / 95.0** | **`+16.90`** | **`+12.22`** |

- **Held-out step-median MAE:** **`3.14 ms`** (< 1 TX slot!). The 3-parameter physical model predicts the direction and magnitude of the V13-vs-V11 median gap out-of-sample on **4/4 held-out identities** without ever seeing those identities during fitting.

---

## 3. Counterfactual Comparison Across All 6 Regimes `[Simulated]`

Pooled across non-trivial selectors `1 (DESC)`, `2 (ASC)`, and `3 (REV)` (for selector `0`, `V13 == V11 == TABLE`, so the difference is `0.00 ms` identically):

| Counterfactual Regime | `[Simulated]` Pooled `V13 - V11` from Cut (ms) | `[Simulated]` Pooled `V13 - V11` from `last_anc_tx` (ms) | Key Takeaway |
|---|---:|---:|---|
| **1. Actual HOPDIAG scheduling** (`cut_phase = 0` deterministic, retain-one) | `+7.49` | `+7.49` | Baseline retain-one phase-beating gap |
| **2. Uniform interruption phases** (`cut_phase ∈ {0..7}` uniform, retain-one) | `+6.91` | `+6.91` | **Does NOT disappear** when `cut_phase` is randomized (`-0.58 ms` change), because `t_TX mod 31.76` is locked to `last_anc_tx` |
| **3. Matched post-interruption TX opportunities** (matched `tx_pos`) | `0.00` | `0.00` | **Disappears identically** once TX opportunity timing relative to `last_anc_tx` is matched |
| **4. Random packet losses** (pre-cut anchor drop + 3 active channels) | `+7.31` | `+7.31` | Persists when anchor drops cleanly while other channels remain open |
| **5. Full RF blackouts** (uniform `60–240 ms` outage, all 4 channels return) | **`-0.34`** | **`-0.04`** | **Disappears completely** — free-running RX scan phase becomes uniform upon link return |
| **6. Persistent loss of one frequency** (1 channel jammed, 3 of 4 remain ON) | `+10.06` | `+10.05` | Largest modeled gap: co-rotating V13 misses `rx_step = 1` at `35.73 ms` and waits `+31.76 ms` |

---

## 4. All 6 TX Permutations vs. `RX = ASC` & Timeout Sensitivity `[Simulated]`

### 4.1 All 6 Cyclic Permutations Against `RX = ASC (0,1,2,3)` `[Simulated]`
| TX Permutation | Retain-One Uniform Phase (ms) | Persistent 1-Ch Jam (ms) | Full RF Blackout (ms) | Relation to `RX = ASC` |
|---|---:|---:|---:|---|
| `0_ASC_0123` *(V13 / Factory)* | `91.39` | `49.20` | `14.89` | Co-rotating (`tx_pos == rx_step`) |
| `1_0132` | `84.78` | `38.24` | `15.59` | Partial mismatch |
| `2_TABLE_0213` *(V11)* | `84.31` | `38.26` | `14.22` | Partial mismatch |
| `3_0231` | `83.75` | `38.83` | `13.30` | Partial mismatch |
| `4_REV_0312` | `84.32` | `38.36` | `13.48` | Partial mismatch |
| `5_DESC_0321` | `85.59` | `39.09` | **`12.27`** | **Counter-rotating (fastest full blackout)** |

### 4.2 Timeout / Dwell Sensitivity Sweep (`T_loss = T_dwell = T`, `RX = ASC`) `[Simulated]`
| Receiver `T_loss = T_dwell` (ms) | `[Simulated]` V13 Mean (ms) | `[Simulated]` V11 Mean (ms) | `[Simulated]` `V13 - V11` (ms) | Favored Firmware |
|---|---:|---:|---:|---|
| `24.00 ms` | 66.80 | 68.53 | `-1.74` | **V13 faster** |
| `28.00 ms` | 59.30 | 65.56 | **`-6.26`** | **V13 faster** |
| `31.76 ms` (`= T_tour`) | 65.21 | 64.93 | `+0.27` | Tied |
| `35.00 ms` | 66.22 | 68.98 | `-2.75` | **V13 faster** |
| `38.50 ms` | 73.49 | 78.66 | **`-5.17`** | **V13 faster** |
| **`42.00 ms`** *(fitted bench RX)* | **92.10** | **84.78** | **`+7.32`** | **V11 faster** |
| `48.00 ms` | 95.99 | 97.33 | `-1.34` | **V13 faster** |

**Central Answer:** Removing `cut_phase = 0` bias alone does **not** eliminate the modeled retain-one gap (`+7.49 ms -> +6.91 ms` `[Simulated]`), because the effect is driven by the beat between `T_tour = 31.76 ms` and this receiver's `T_loss ≈ 42 ms, T_dwell ≈ 41 ms`. However, removing the single-channel retain-one geometry (full RF blackouts) **completely eliminates** the gap (`-0.34 ms` `[Simulated]`), and a `±4 ms` shift in receiver timeout/dwell **reverses its sign** in V13's favor.
