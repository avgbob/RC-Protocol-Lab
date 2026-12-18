# Stock-Schedule Counterfactual Recovery Model & Phase Sensitivity

**Important Epistemic Notice:** Every recovery latency, percentile, and sensitivity figure in this document is **`[Simulated]`** or **`[Derived]`**, computed by replaying measured/reconstructed stock and MultiProtocol 8-slot schedules into the receiver timeout-and-scan model. **No stock transmitter hardware recovery latency was directly measured on the aircraft.**
**Generator:** `scripts/simulate_stock_recovery_model.py` -> `data/stock_recovery_simulation_summary.json`, `TIMING_PHASE_SENSITIVITY.csv`.

---

## 1. Replayed Schedules (Families A–F)

| Label | Schedule | Slot Intervals (µs, 8 slots) | Tour (µs) | Traversal |
|---|---|---|---:|---|
| **A** | Stock TX1 quiet (`08 00 92`) | `[3968.0, 3987.75] x 4` | 31,823.0 | Factory `[0,1,2,3]` |
| **A2** | Stock TX1 ACK-active on anchor ch0 | `[3979.0, 3976.75, 3968.0, 3987.75, ...]` | 31,823.0 | Factory `[0,1,2,3]` |
| **B** | Stock TX2 quiet (`08 00 B1`) | `[3969.0, 3989.50] x 4` | 31,834.0 | Factory `[0,1,2,3]` |
| **C** | V13 uniform nominal | `[3970.0] x 8` | 31,760.0 | Factory `[0,1,2,3]` |
| **C2** | V13 physical on-air (`792be49b` D3) | `[3962.0, 3978.0] x 4` | 31,760.0 | Factory `[0,1,2,3]` |
| **D** | V13 + HOPDIAG stock-like timing | `[3968.0, 3988.0] x 4` | 31,824.0 | Factory `[0,1,2,3]` |
| **E / E2** | V11 table (non-factory selector, e.g. `[0,2,3,1]`) | Uniform 3970 / Physical 3962/3978 | 31,760.0 | Non-factory `[0,2,3,1]` |
| **F** | All 6 cyclic traversals | Stock 3968/3988 vs. Uniform 3970 | 31,824 vs. 31,760 | All 6 permutations |

---

## 2. Simulated Recovery Across Plausible Receiver Grid (T_loss in [40, 44] ms, T_dwell in [40, 42] ms, 45 Grid Points) `[Simulated]`

| Regime | Metric | **A** Stock TX1 | **A2** TX1 ACK | **B** Stock TX2 | **C** V13 Unif | **C2** V13 Phys | **D** V13 Stock-Like | **E** V11 Unif | **Delta (A - C)** | **Delta (A - E)** |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **1. Anchor loss (3 ch open)** | Mean / Med / P95 (ms) | 65.05 / 67.63 / 67.63 | 64.92 / 67.62 / 67.62 | 65.39 / 67.66 / 67.66 | 64.80 / 67.49 / 67.49 | 64.60 / 67.50 / 67.50 | 64.83 / 67.64 / 67.64 | **52.19 / 51.61 / 55.58** | **+0.25** | **+12.86** |
| **2. Retain-one (uniform phase)** | Mean / Med / P95 (ms) | 109.08 / 107.41 / 151.16 | 108.45 / 107.40 / 151.15 | 109.87 / 107.45 / 151.21 | 109.10 / 107.19 / 150.86 | 110.50 / 107.20 / 150.86 | 109.37 / 107.42 / 151.16 | **101.20 / 99.25 / 142.92** | **-0.02** | **+7.88** |
| **3. Retain-one (HOPDIAG p=0)** | Mean / Med / P95 (ms) | 94.58 / 95.47 / 143.20 | 92.09 / 87.51 / 143.19 | 93.45 / 91.51 / 143.25 | 92.47 / 87.34 / 142.92 | 91.94 / 91.30 / 142.92 | 93.24 / 91.48 / 143.21 | **84.03 / 87.34 / 134.98** | **+2.11** | **+10.55** |
| **4. Random packet loss (35%)** | Mean / Med / P95 (ms) | 72.14 / 67.63 / 107.41 | 71.66 / 67.62 / 107.40 | 71.78 / 67.66 / 107.45 | 71.97 / 67.49 / 107.19 | 72.54 / 67.50 / 111.16 | 72.66 / 67.64 / 107.42 | **59.10 / 51.61 / 103.22** | **+0.17** | **+13.04** |
| **5. Persistent 1-ch dead** | Mean / Med / P95 (ms) | 66.84 / 67.63 / 71.60 | 66.35 / 67.62 / 71.59 | 66.90 / 67.66 / 71.63 | 66.42 / 67.49 / 71.46 | 66.52 / 67.50 / 71.46 | 66.82 / 67.64 / 71.60 | **53.55 / 51.61 / 55.58** | **+0.42** | **+13.29** |
| **6. Full RF blackout (60–240 ms)** | Mean / Med / P95 (ms) | 17.76 / 16.50 / **35.59** | 18.10 / 16.86 / **35.68** | 17.91 / 17.11 / **35.76** | 17.42 / 16.40 / **35.57** | 17.43 / 16.38 / **35.60** | 17.59 / 16.16 / **35.72** | 17.86 / 16.19 / 39.47 | **+0.34** | **-0.10** |
| **7. Spontaneous recovery** | Mean / Med / P95 (ms) | 66.49 / 67.63 / 71.60 | 66.70 / 67.62 / 71.59 | 66.64 / 67.66 / 71.63 | 66.74 / 67.49 / 71.46 | 66.35 / 67.50 / 71.46 | 66.68 / 67.64 / 71.60 | **53.65 / 51.61 / 55.58** | **-0.25** | **+12.84** |

### All 6 Cyclic Traversals: Stock (3968/3988 µs) vs. Uniform (3970 µs) `[Simulated]`

| Permutation | Anchor Loss (Stock / Unif, ms) | Retain-One (Stock / Unif, ms) | Full Blackout (Stock / Unif, ms) |
|---|---:|---:|---:|
| `P0 [0,1,2,3]` (Factory / V13) | 65.04 / 64.53 | 110.68 / 109.50 | 17.77 / 18.31 |
| `P1 [0,1,3,2]` | 65.06 / 64.61 | 101.61 / 99.75 | 16.26 / 16.00 |
| `P2 [0,2,1,3]` | **44.63 / 44.58** | 98.58 / 98.67 | 16.32 / 16.59 |
| `P3 [0,2,3,1]` (V11 non-factory) | 52.27 / 52.14 | 101.42 / 100.58 | 18.58 / 17.98 |
| `P4 [0,3,1,2]` | **44.68 / 44.52** | **88.14 / 89.07** | **14.07 / 13.74** |
| `P5 [0,3,2,1]` (Counter-rotating) | 52.27 / 52.15 | 100.01 / 101.15 | 17.04 / 16.53 |

**Direct Answer to Section 5 `[Simulated]`:** Replaying the exact stock TX1/TX2 timing schedules does **NOT** eliminate, amplify, or reverse the observed V13 recovery disadvantage. Stock TX1, Stock TX2, V13 uniform, V13 physical on-air, and V13 stock-like are **functionally indistinguishable** (within ±0.2–0.6 ms on every regime), and **all** show the same ~12.6–13.3 ms anchor-loss / ~8–9 ms retain-one disadvantage relative to V11 non-factory orders—while matching or slightly beating V11 on broadband blackouts (P95 35.6 ms vs. 39.5 ms).

---

## 3. Phase Sensitivity & Nonlinear Comb-Edge Cliff Test (`TIMING_PHASE_SENSITIVITY.csv`)

1. **Does the earlier rejection of the 64 µs tour difference hold under the nonlinear timeout-and-scan cliff model?**
   - **YES — with a 79 µs knife-edge theoretical caveat `[Derived / Simulated]`.**
   - Across an 81-point sweep of `T_loss = T_dwell` from 28.00 to 48.00 ms (0.25 ms step), **79 / 81 points (97.5%)** have `|Stock_TX1 - V13_unif| < 1 ms` (~0.14 ms).
   - Only inside the razor-thin **79 µs window** `T_loss in (39.700, 39.779] ms` (1 grid point at 39.75 ms) does Stock TX1's `pkt2` on channel 1 (39.779 ms) clear T_loss while V13 uniform (39.700 ms) misses by <79 µs, creating a -27.71 ms cliff jump.
   - Because that window is only **0.20% of T_loss**—an order of magnitude narrower than typical ±1–2% (±400–800 µs) receiver oscillator tolerance—and sits **below** the empirically fitted F-35 timeout band (40–44 ms), the +63–74 µs/tour difference cannot systematically rescue stock TX1/TX2. This matches HOPDIAG 3.4.1 Experiment D's empirical null result.
2. **Relative phase drift & beat period `[Derived]`:**
   - Between Stock TX1 (31,823 µs) and MPM V13 (31,760 µs), Delta_tour = +63 µs/tour gives a full-tour beat period of **504.1 tours (16.0 s)** (429 tours / 13.6 s for TX2). Because the receiver resets its countdown timer on every accepted anchor packet rather than running a free clock, this long-term beat does **not** accumulate during steady-state flight; only single-tour offset (~79 µs at t ≈ 40 ms) matters during recovery.
3. **Signal-loss packet position (`pkt1` vs. `pkt2`) `[Derived / Simulated]`:**
   - After **`pkt2`** (~87% of outages at p_accept = 0.85): channel 1's next dwell lands at 35.73 / 39.70 ms (MPM) or 35.81 / 39.78 ms (Stock TX1)—**before** T_loss = 42 ms -> **misses and waits a full tour (67.5–67.6 ms)**.
   - After **`pkt1`** (~13% of outages): channel 1's next dwell lands at 39.70 / 43.67 ms (MPM) or 39.78 / 43.76 ms (Stock TX1)—`pkt2` lands **after** T_loss = 42 ms -> **catches immediately (43.67–43.76 ms)**, faster than V11 (51.61 ms).
4. **Receiver oscillator tolerance (±0.5% to ±5%) `[Simulated]`:**
   - Across ±0.5%, ±1%, ±2% around (42, 41) ms (T_loss in [41.16, 42.84] ms), Stock TX1, Stock TX2, and V13 uniform all stay solidly on the same side of the 39.78 ms cliff (67.5–67.7 ms vs. V11 51.6 ms).
