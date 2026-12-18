# Burst Loss, Outage Distribution, and Recovery Analysis (V11 vs. V13)

**Scope:** Investigates whether average steady-state reply rates conceal differences in burst losses, consecutive missed anchor opportunities, worst-case recovery latency, anchor instability, or interruption recovery between V11 (`TABLE`) and V13 (`sum & 3` matched traversal). All values are computed directly from raw logs by `scripts/analyze_v11_v13_rf_audit.py` (`audit_metrics_summary.json`).

---

## 1. Steady-State Burst Losses & Anchor Migrations (570 Pre-Cut Windows)

Because the receiver replies only on its single active anchor channel (~2 slots per 8-slot tour = every 31.76 ms), burst losses are measured as **consecutive missed anchor-channel opportunities** (1 missed opportunity = 1 slot on anchor without valid `e`/`s` reply; 2 missed opportunities = 1 full 31.76 ms tour without reply).

| Identity | V13 Order | TX Order | Trials | Anchor Rate (%) | Median Max Consec. Miss | Worst Max Consec. Miss | Outages ≥4 Opps (≥64 ms) | Outages ≥8 Opps (≥127 ms) | Steady-State Migrations | PID +1 mod 4 (%) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `08 00 B1` | `DESC` | `TABLE` (V11) | 35 | 79.3 | 2.0 | 18 | 6 | 1 | 1 | 100.0 |
| `08 00 B1` | `DESC` | **`DESC` (V13)** | 35 | 79.4 | 3.0 | **118** | 12 | 4 | **4** | 100.0 |
| `08 00 B1` | `DESC` | `ASC` | 35 | 80.3 | 2.0 | 32 | 9 | 1 | 1 | 100.0 |
| `08 00 8E` | `ASC` | `TABLE` (V11) | 20 | 82.1 | 3.0 | 18 | 4 | 1 | 1 | 100.0 |
| `08 00 8E` | `ASC` | **`ASC` (V13)** | 20 | 83.6 | 2.5 | 18 | 3 | 1 | 1 | 100.0 |
| `08 00 8E` | `ASC` | `DESC` | 20 | 84.3 | 2.0 | 4 | 1 | 0 | 0 | 100.0 |
| `08 00 92` | `ASC` | `TABLE` (V11) | 20 | 83.8 | 3.0 | 6 | 3 | 0 | 0 | 100.0 |
| `08 00 92` | `ASC` | **`ASC` (V13)** | 20 | 83.6 | 2.5 | 4 | 2 | 0 | 0 | 100.0 |
| `08 00 92` | `ASC` | `DESC` | 20 | 84.6 | 2.0 | 3 | 0 | 0 | 0 | 100.0 |
| `09 00 91` | `ASC` | `TABLE` (V11) | 20 | 82.8 | 2.0 | 5 | 2 | 0 | 0 | 100.0 |
| `09 00 91` | `ASC` | **`ASC` (V13)** | 20 | 87.0 | 2.0 | 6 | 1 | 0 | 0 | 100.0 |
| `09 00 91` | `ASC` | `DESC` | 20 | 84.7 | 2.0 | 6 | 3 | 0 | 0 | 100.0 |
| `2F 00 3D` (neg. ctrl) | `TABLE` | **`TABLE` (V11==V13)** | 20 | 69.9 | 4.0 | 12 | 25 | 4 | 0 | 100.0 |
| `2F 00 3D` (neg. ctrl) | `TABLE` | `ASC` | 20 | 71.9 | 3.0 | 9 | 15 | 1 | 0 | 100.0 |
| `2F 00 3D` (neg. ctrl) | `TABLE` | `DESC` | 20 | 73.6 | 3.0 | 7 | 12 | 0 | 0 | 100.0 |

**Key findings on steady-state burst stability:**
1. **No systematic steady-state burst advantage for V13.** Median worst consecutive miss per trial is 2–3 anchor opportunities (1–1.5 tours = 32–48 ms) across all orders on rows 0 and 4.
2. **Notable adversarial anomaly on `08 00 B1 DESC` (V13):** While average anchor reply rate on `08 00 B1` was identical (`79.4%` V13 vs `79.3%` V11), `08 00 B1 DESC` experienced **4 steady-state anchor migrations** and a max consecutive miss run of **118 anchor opportunities** (during a spontaneous anchor migration inside a pre-cut window) versus 1 migration / 18 misses under V11 `TABLE`. A similar single-event migration spike occurred on `08 05 92 DESC` (max 86) and `08 00 97 TABLE` (max 35). Because these are sparse session-level events, they do not establish a deterministic V13 defect, but they confirm that average reply rates **can** mask rare anchor-instability episodes.
3. **Negative control confirms physical-channel dominance:** `2F 00 3D` (row 3, weaker RF channel 21/36/52/68) exhibited far more ≥4-opportunity outages (12–25 per 20 trials) across all three orders than rows 0 and 4—with `TABLE` (where V11 == V13) having the highest count (25 vs 15 and 12).

---

## 2. Retain-One Recovery Latency & Worst-Case Outages

When 3 of 4 channels are suppressed and only a single non-anchor channel is retained, the receiver must time out its lost anchor and step through its internal `sum & 3` recovery cycle to find the kept channel.

### 2.1 Direct V11 vs. V13 Identities (Non-Anchor Kept Channels)

| Identity | V13 Order | Arm | `n` | RX Steps (1,2,3) | First Reply Med / Mean / Max (ms) | Excess Med / Mean (ms) | Kept Quality (%) | Max Outage (slots) | Resume Med (ms) |
|---|---|---|---:|---|---|---|---:|---:|---:|
| `08 00 B1` | `DESC` | V11 `TABLE` | 25 | (13, 8, 4) | 55.6 / 70.3 / 246.1 | 31.8 / 52.6 | 78.0 | 62 | 7.9 |
| `08 00 B1` | `DESC` | **V13 `DESC`** | 25 | (5, 13, 7) | **103.2 / 128.0 / 929.0** | **95.3 / 109.9** | 79.4 | **234** | 0.0 |
| `08 00 8E` | `ASC` | V11 `TABLE` | 14 | (3, 9, 2) | 79.4 / 76.3 / 119.1 | 63.5 / 57.0 | 79.5 | 134 | 7.9 |
| `08 00 8E` | `ASC` | **V13 `ASC`** | 14 | (4, 5, 5) | **97.2 / 117.1 / 277.9** | **81.4 / 97.8** | 75.6 | 70 | 11.9 |
| `08 00 92` | `ASC` | V11 `TABLE` | 15 | (6, 3, 6) | 71.5 / 81.0 / 142.9 | 63.5 / 63.5 | 83.6 | 54 | 7.9 |
| `08 00 92` | `ASC` | **V13 `ASC`** | 16 | (4, 6, 6) | **103.2 / 97.5 / 154.8** | **95.3 / 79.7** | 80.5 | 39 | 7.9 |
| `09 00 91` | `ASC` | V11 `TABLE` | 15 | (6, 7, 2) | 71.5 / 80.5 / 214.4 | 63.5 / 61.9 | 81.1 | 54 | 7.9 |
| `09 00 91` | `ASC` | **V13 `ASC`** | 16 | (4, 5, 7) | **119.1 / 106.8 / 246.1** | **95.3 / 87.8** | 82.0 | 62 | 7.9 |

**Two distinct causes explain why V13 was slower in every single direct identity:**
1. **Confounder — `RX_step` imbalance:** Because trials were chained without resetting the anchor, V11 `TABLE` sessions happened to receive more `RX_step = 1` trials and fewer `RX_step = 3` trials (most visibly on `08 00 B1`: 13 step-1 vs 5 step-1).
2. **Genuine exploratory effect — `(RX_step, TX_pos)` phase-beating:** Even after equal-weighting `RX_step ∈ {1, 2, 3}` per identity, V13 remained **+24.8 ms slower** (95% CI `[+11.2, +38.5] ms`, 4/4 identities in the same direction). And the worst non-touch outage in the entire dataset (**929.0 ms**, 234 slots, `ident=B1, sess=4, tr=2, anc=42→kept=57, operator_touch=False`) occurred under V13's exact stock order (`DESC`, `RX_step = 3, TX_pos = 3`).

### 2.2 Exploratory Discovery: `(RX_step, TX_pos)` Phase-Beating Grid (All 8 Multi-Order Identities, `n = 456` Clean Non-Anchor Trials)

| `RX_step` | `TX_pos` | Matched (`TX_pos == RX_step`)? | `n` | First Opp Med (ms) | First Reply Med (ms) | First Reply Mean (ms) | Excess Med (ms) | Zero-Miss Recoveries (%) |
|---:|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | **1** | **Yes (V13)** | 36 | 15.88 | **47.64** | **52.27** | **31.76** | **0.0%** |
| 1 | 2 | No | 35 | 23.82 | 23.82 | 29.60 | 0.00 | **62.9%** |
| 1 | 3 | No | 76 | 15.88 | 39.70 | 43.62 | 31.76 | 28.9% |
| 2 | 1 | No | 29 | 23.82 | 87.34 | 93.09 | 63.52 | 0.0% |
| 2 | **2** | **Yes (V13)** | 77 | 23.82 | **87.34** | **105.13** | **63.52** | 0.0% |
| 2 | 3 | No | 35 | 15.88 | 71.46 | 73.73 | 63.52 | 0.0% |
| 3 | 1 | No | 55 | 23.82 | 119.10 | 118.88 | 95.28 | 0.0% |
| 3 | 2 | No | 32 | 23.82 | 119.10 | 127.91 | 95.28 | 0.0% |
| 3 | **3** | **Yes (V13)** | 40 | 15.88 | **134.98** | **154.63** | **127.04** | 0.0% |

**Physical mechanism (EXPLORATORY):**
- In HOPDIAG's retain-one cut, suppression begins at a fixed phase relative to the anchor dwell, and the receiver's anchor-loss timeout is ~24–32 ms (~1 tour).
- When `TX_pos == 1` and `RX_step == 1` (which happens for **every** `RX_step = 1` transition under V13!), the TX visits the kept channel at ~15.9 ms—**before** the receiver has finished timing out its lost anchor—resulting in **0.0% (0/36)** zero-miss recoveries and forcing an extra 31.76 ms tour (median 47.6 ms). By contrast, `TX_pos == 2` arrives at ~23.8 ms—just *after* the receiver steps to `RX_step = 1`—yielding **62.9% (22/35)** immediate zero-miss recoveries (median 23.8 ms).
- The same phase-quantization penalty repeats at `RX_step = 2` (`+22.6 ms`, Holm `p = 0.017`) and `RX_step = 3` (`+32.4 ms`, Holm `p = 0.028`), where `TX_pos == 3` arrives just before the RX finishes stepping to channel 3, adding a 4th tour (median 135.0 ms).
- **Crucial caveat:** This effect is **exploratory** and coupled to HOPDIAG's deterministic cut-start phase. Under random-phase real-world RF fades, the arrival phase averages over `[0, 31.76) ms`, so this bench penalty is **not** proof that V13 is slower in flight. However, it decisively disproves any claim that V13's matched traversal inherently accelerates or eliminates retain-one dropouts.

---

## 3. Controlled Blackout Interruptions (`EXP4` & `E2`)

- **HOPDIAG 3.4 `EXP4` (`08 00 92`, `TABLE` only):** 72/72 frozen-gap trials (16–128 ms) failed with TX-complete timeout (`reason = 2`, `R_TXTO`) due to a wake-timing bug and are **INVALID**. 18 advancing/probe trials were valid.
- **HOPDIAG 3.4.1 `E2` (`08 00 92`, `TABLE` only):** Fixed wake timing yielded 27/27 valid trials (9 advancing, 18 frozen across 24–95 ms, 0 TX timeouts, `L_tx_complete = 1` on 18/18 frozen gaps). Recovery latency after blackout end was **23.8–35.7 ms** median across all gap lengths; receiver channel steps increased with gap duration, with no detectable difference between frozen and advancing blackouts (not established equivalent). Because `E2` tested **`TABLE` order only**, it provides **zero** direct V11-vs-V13 comparison data.
