# Negative-Control Reassessment & True Identical-Traversal Repeatability

- **Follow-up to:** Commit `ad909980f6721ed37c13cec6f2ad332f129f02f8` (preserved untouched)
- **Reproducible script:** `scripts/analyze_recovery_phase_bias.py`

---

## 1. Transparent Correction Regarding `2F 00 3D`

In the original audit (`ad90998`), the `2F 00 3D` identity (selector `0`, where both V11 and V13 produce `TABLE` order) was cited as a *"negative control"* when comparing `TABLE` against `ASC` (`-2.01 pp`) and `DESC` (`-3.70 pp`).

**Correction:** That framing was imprecise. While `2F 00 3D` is an identical-firmware identity (`V11 == V13 == TABLE`), **comparing `TABLE` vs. `ASC` or `TABLE` vs. `DESC` on `2F 00 3D` is NOT a genuine identical-traversal negative control**, because the transmitted channel permutation actually changes between sessions! Any difference between `TABLE` and `ASC`/`DESC` on `2F 00 3D` confounds sequential-session drift with genuine traversal-order changes.

---

## 2. True Identical-Traversal Repetitions Found Across the Dataset

Searching all HOPDIAG 3.3/3.4, Dec 15 A/B, and Dec 17 `f35cal 4` logs yields **five** genuine identical-traversal repetition sets (exact same identity, row, and transmitted channel permutation):

### 2.1 HOPDIAG 3.3 — `08 00 97` Repeated `TABLE` vs. `TABLE` (4 Independent Sessions)
| Session Index | Non-Anchor Trials (`n`) | Steps `(1, 2, 3)` | Pre-Cut Anchor Reply Rate (%) | `t_from_meas` Med / Mean (ms) | `t_from_last_anc_tx` Med / Mean (ms) |
|---:|---:|---|---:|---:|---:|
| `14` | 15 | `[6, 4, 5]` | `78.96%` | 99.2 / **90.0** | 111.2 / 106.1 |
| `21` | 11 | `[7, 3, 1]` | `80.11%` | 47.6 / **57.7** | 55.6 / 74.7 |
| `22` | 10 | `[5, 2, 3]` | `81.56%` | 61.5 / **68.3** | 79.4 / 87.3 |
| `23` | 8 | `[6, 1, 1]` | `76.95%` | 49.6 / **59.6** | 53.6 / 73.4 |
| **Max − Min Spread (Same `TABLE` Order)** | — | — | **`4.61 pp`** | **`51.6 ms` med / `32.3 ms` mean** | **`57.6 ms` med / `32.7 ms` mean** |

*(Note: part of the `32.3 ms` spread reflects random `rx_step` composition imbalance across sessions — e.g., session 14 had 5 step-3 trials vs. 1 in sessions 21 and 23 — which is exactly why step-balanced comparisons and interleaved rounds are mandatory.)*

### 2.2 HOPDIAG 3.3 — `08 00 B1` Repeated Same-Order Sessions (`TABLE`, `DESC`, `ASC`)
| Order (Identical Within Pair) | Session A vs. B | Pre-Cut Anchor Reply Rate (%) | Spread (`pp`) | `t_from_meas` Mean A vs. B (ms) | Spread (`ms`) |
|---|---|---:|---:|---:|---:|
| **`TABLE` vs. `TABLE`** | Sess 3 vs. Sess 5 | `82.55%` vs. `75.72%` | **`-6.83 pp`** | `60.2` vs. `84.0` | **`+23.8 ms`** |
| **`DESC` vs. `DESC`** | Sess 1 vs. Sess 6 | `83.24%` vs. `80.80%` | `-2.44 pp` | `107.9` vs. `147.2` | `+39.3 ms` *(incl. 929 ms)* |
| **`ASC` vs. `ASC`** | Sess 2 vs. Sess 7 | `82.55%` vs. `82.71%` | `+0.16 pp` | `76.4` vs. `83.6` | `+7.2 ms` |

### 2.3 Dec 17 `f35cal 4` — `A1-current-c` vs. `A2-current` (True `TABLE` vs. `TABLE`, 14 Runs Each)
- Same identity, same Row 3, same `O=1 (TABLE)` order, physically undisturbed bench (~12 min apart):
  - `A1-current-c`: mean `83.89%`, SD `1.66 pp` (`n = 14`)
  - `A2-current`: mean `83.63%`, SD `4.04 pp` (`n = 14`)
  - **Visit-to-visit drift:** **`-0.26 pp`** (demonstrating that a fixed, undisturbed bench achieves sub-1 pp repeatability).

### 2.4 Dec 17 `f35cal 4` — `D1-order-jump` Within-Arm Repeatability (4 Runs/Arm)
- `SW_V11` (`TABLE`, 4 interleaved runs): `85.4, 85.4, 87.6, 85.8%` → **SD = `1.05 pp`**
- `SW_V13` (`DESC`, 4 interleaved runs): `85.4, 83.8, 81.8, 89.0%` → **SD = `3.05 pp`**

### 2.5 Dec 15 A/B — `V2B` vs. `V3B` (True `ASC` vs. `ASC` Across Two Visits)
- Hands-off phases (`p2-preact`, `p3-init`, `p4-postact`, `p5-sticks`): drift **`+0.44` to `+0.84 pp`**.
- Power-cycle phase (`p6-powercycle`): drift **`-8.48 pp`** (`86.60%` vs. `78.12%`), showing that re-initializing/re-binding introduces far more variance than hands-off switching.

---

## 3. Does This Change the Earlier Conclusions?

**Yes — it sharpens them in two important ways:**
1. **Sequential-session HOPDIAG drift is *larger* than previously estimated from `2F 00 3D`:** True `TABLE`-vs-`TABLE` repetitions in HOPDIAG 3.3 exhibit **`±4.6 to ±6.8 pp`** steady-state spread and **`+23.8 to +32.3 ms`** mean retain-one spread — **comparable in magnitude to the entire observed `+24.8 ms` V13-vs-V11 mean difference**! This further confirms that non-interleaved HOPDIAG sessions cannot establish a reliable mean-recovery effect size on their own.
2. **Interleaved, undisturbed no-rebind switching is dramatically quieter (`SD = 1.05–3.05 pp`, `-0.26 pp` A1/A2 drift):** Any follow-up bench test should prioritize fast within-session interleaving without rebinding and include a genuine **`TABLE`-vs-`TABLE`** null arm (not `TABLE`-vs-`ASC` on `2F 00 3D`).
