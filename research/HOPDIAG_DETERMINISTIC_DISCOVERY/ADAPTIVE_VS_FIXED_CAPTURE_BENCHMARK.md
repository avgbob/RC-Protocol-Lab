# Adaptive vs. Fixed Capture Efficiency Benchmark

**Script:** `hopdiag_discovery/benchmark.py`  
**Outputs:** `benchmarks/benchmark_results.csv`, `benchmarks/benchmark_results.json`  
**Design:** 4 planners × 7 scenarios = **28 deterministic runs** covering historical F35 replay, a non-SGF22 4-byte-ID synthetic protocol, and 5 adversarial failure modes.

---

## 1. Aggregate Comparison Across All 7 Scenarios

| Planner | Total Captures | Operator Actions | Power Cycles | Est. Bench Time (s) | Incorrect Conclusions | Appropriate Abstention / Misspecification |
|---|---:|---:|---:|---:|---:|---:|
| `fixed_exhaustive` | 55 | 110 | 55 | 2,235.0 | **0** | 3 / 3 |
| `sequential_rule` | 19 | 38 | 19 | 700.0 | **0** | 3 / 3 |
| `entropy_info_gain` | **17** | **34** | **17** | **630.0** | **0** | 3 / 3 |
| `minimax_separation` | **17** | **34** | **17** | **630.0** | **0** | 3 / 3 |

**Efficiency gain:** Both `minimax_separation` and `entropy_info_gain` reduce captures, operator actions, and physical power cycles by **69.1%** (17 vs. 55) and estimated bench time by **71.8%** (630 s vs. 2,235 s) compared to `fixed_exhaustive`, while maintaining **0 incorrect conclusions** across every normal and adversarial scenario. Crucially, `minimax_separation` achieves this with **zero invented priors**.

---

## 2. Per-Scenario Breakdown (Selected Planners)

| Scenario | Category | `fixed_exhaustive` (cap / t / status) | `sequential_rule` (cap / t / status) | `minimax_separation` (cap / t / status) |
|---|---|---|---|---|
| `S1_F35_Historical_Row_Wrap` | `HISTORICAL_REPLAY` | 12 / 475 s / `CONVERGED` | 3 / 105 s / `CONFIRMED` | **3 / 105 s / `CONFIRMED`** |
| `S2_Synth_NonSGF22_4B_Mod6` | `SYNTHETIC_SIMULATION` | 15 / 675 s / `CONVERGED` | 4 / 180 s / `CONFIRMED` | **3 / 135 s / `CONFIRMED`** |
| `S3_Adv_Missing_Captures` | `ADVERSARIAL` | 8 / 320 s / `CONVERGED` | 3 / 105 s / `CONFIRMED` | **3 / 105 s / `CONFIRMED`** |
| `S4_Adv_Noisy_And_Dropped` | `ADVERSARIAL` | 12 / 475 s / `CONVERGED` | 5 / 175 s / `CONFIRMED` | **4 / 150 s / `CONFIRMED`** |
| `S5_Adv_Model_Misspecification` | `ADVERSARIAL` | 1 / 30 s / `MODEL_MISSPECIFICATION` | 2 / 60 s / `MODEL_MISSPECIFICATION` | **2 / 60 s / `MODEL_MISSPECIFICATION`** |
| `S6_Adv_Ambiguous_Unobservable_ID1` | `ADVERSARIAL` | 4 / 140 s / `ABSTAIN_UNRESOLVABLE` | 2 / 75 s / `ABSTAIN_UNRESOLVABLE` | **2 / 75 s / `ABSTAIN_UNRESOLVABLE`** |
| `S7_Adv_Correlated_Sel3_Only` | `ADVERSARIAL` | 3 / 120 s / `ABSTAIN_UNRESOLVABLE` | 0 / 0 s / `ABSTAIN_UNRESOLVABLE` | **0 / 0 s / `ABSTAIN_UNRESOLVABLE`** |

---

## 3. Key Takeaways

1. **Zero-Capture Abstention on Correlated Probes (`S7`):** When all available probes fall into a single correlated residue class (`sel = 3`), `minimax_separation` and `entropy_info_gain` detect *before executing a single capture* that no probe separates the 3 competing hypotheses, abstaining at **0 captures / 0 s** instead of wasting 3 power cycles.
2. **Noise Resilience (`S4`):** With invalid frame drops and 2-value measurement uncertainty sets on `08 02 F7` and `10 01 F0`, `minimax_separation` safely retains all hypotheses compatible with the uncertainty interval and converges cleanly in 4 captures (150 s) with 0 errors.
3. **Why `MinimaxSeparationPlanner` Is Preferred Over `EntropyInfoGainPlanner` by Default:** On this benchmark both match at 17 captures / 630 s, but `minimax_separation` requires **no prior probability distribution** and therefore cannot be misled by uncalibrated uniform priors on asymmetric hypothesis spaces.
