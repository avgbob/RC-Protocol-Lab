# Receiver Performance Evidence Matrix (V11 vs. V13)

This matrix separates **verified mathematical/firmware facts** from **experimentally tested RF link outcomes**, evaluates competing hypotheses **H0–H4**, preserves original preregistered verdicts, labels newly discovered patterns as **exploratory**, and explicitly tracks what remains unmeasured.

---

## 1. Competing Hypotheses Evaluation

| Hypothesis | Statement | Supporting Evidence | Contradicting / Limiting Evidence | Overall Status |
|---|---|---|---|---|
| **H0** | Traversal order has no measurable effect on RF link performance | • `D1-order-jump` (4 interleaved pairs, live-switched, same ID/row): `-1.05 pp` (`p = 0.75`)<br>• HOPDIAG steady-state pooled across 4 direct V11-vs-V13 IDs: `+1.44 pp` (sign-flip `p = 0.25`, Holm `p = 1.00`)<br>• Dec 15 A/B hands-off rest (`p2`: `-0.22 pp`) & active sticks (`p5`: `-0.32 pp`)<br>• `C=1` calibration rules out RF hop-distance / PLL timing overhead (8 µs split is SPI `RF_CH` write only) | • **0/29 comparisons establish equivalence** within `+/-3.0 pp` or `+/-16.0 ms`<br>• Exploratory retain-one `(RX_step, TX_pos)` phase-beating effect survives Holm correction at RX steps 2 (`p = 0.017`) and 3 (`p = 0.028`)<br>• Selector 3 (`REV`) never transmitted; control acceptance unmeasured | **Consistent with steady state, NOT proven equivalent** |
| **H1** | Factory-matching traversal (V13) improves receiver performance | • Nominally positive steady-state diff on `09 00 91` (`+4.18 pp`, raw `p = 0.040`)<br>• Dec 15 `p3_init` (`+7.14 pp`, Holm `p = 0.006`) | • `09 00 91` fails multiple-comparison correction (Holm `p = 0.950`, FDR `p = 0.152`) and is within negative-control drift (`2F 00 3D`: `-2.01` to `-3.70 pp`)<br>• Dec 15 `p3_init` is explicitly confounded by documented Phase-3 operator procedure change + unknown V13 selector for `...B4`<br>• Retain-one recovery was **slower**, not faster, under V13 on **4/4** direct IDs | **Not supported** |
| **H2** | Factory-matching traversal (V13) worsens receiver performance under some conditions | • Retain-one non-anchor recovery slower under V13 on **4/4** direct IDs (step-balanced `+24.8 ms`, 95% CI `[+11.2, +38.5] ms`)<br>• Exploratory `TX_pos == RX_step` phase-beating slower at RX steps 1 (`+13.1 ms`), 2 (`+22.6 ms`, Holm `p = 0.017`), and 3 (`+32.4 ms`, Holm `p = 0.028`)<br>• Worst non-touch outage (**929.0 ms**) and 4 steady-state migrations occurred on `08 00 B1 DESC` (V13) | • Retain-one phase penalty is coupled to HOPDIAG's fixed cut-start phase relative to anchor dwell; random-phase real-world fades average over `[0, 31.76) ms`<br>• No steady-state reply-rate degradation observed (`D1`: `-1.05 pp`, `p = 0.75`; pooled HOPDIAG: `+1.44 pp`)<br>• Sparse migration spikes also appeared on `08 05 92 DESC` and `08 00 97 TABLE` | **Exploratory support in bench retain-one geometry; NOT confirmed in steady state or flight** |
| **H3** | Traversal primarily affects recovery after interruptions rather than steady-state reception | • Steady-state reception is single-anchor gated (`Mode X = X_NONE`), making non-anchor ordering invisible during steady lock<br>• Forced retain-one recovery exposes direct interaction between TX slot phase (`TX_pos`) and RX internal `sum & 3` scan steps (`RX_step`) | • Tested recovery data (`retain-one`) showed a **phase penalty**, not a speed-up, for V13<br>• Controlled blackout experiments (`E2`, 24–95 ms) tested `TABLE` order only, so blackout reacquisition under V13 vs V11 is untested | **Mechanistically supported, direction does NOT favor V13** |
| **H4** | Apparent differences are attributable to physical frequency, geometry, interference, activation state, instrumentation, or acquisition history | • Active stick input shifts reply rate by **+13–15 pp** (85% → 99%)<br>• Physical weak channels (15–21, 49) & row 3 (`2F 00 3D` ~70–74% vs row 4 ~83–87%) shift reply rate by **10–15 pp**<br>• Acquisition history (`RX_step` imbalance) shifted unstratified `08 00 B1` recovery by **~30–40 ms**<br>• Negative control `2F 00 3D` (`V11 == V13`) shows **±2–4 pp** sequential-session drift<br>• Dec 15 `p3_init` `+7.14 pp` explained by operator cue change; `EXP4` 72/72 timeouts explained by firmware wake bug | • Does not explain away the stratified `(RX_step, TX_pos)` phase-beating effect, which persists across all 8 multi-order identities after removing `RX_step` imbalance and touch-flagged trials | **Strongly supported as dominant variance source** |

---

## 2. Negative Control & Direct-Comparison Summary

| Identity | Row | `sum & 3` | V11 Order | V13 Order | Role | Steady-State Diff (V13 - V11) | Retain-One 1st Reply Diff (V13 - V11) | Notes |
|---|---:|---:|---|---|---|---:|---:|---|
| `2F 00 3D` | 3 | 0 | `TABLE` | `TABLE` | **Negative Control (V11 == V13)** | `-2.01 pp` vs ASC; `-3.70 pp` vs DESC | `+1.99 ms` vs ASC; `+30.50 ms` vs DESC | Calibrates sequential-session drift (±2–4 pp) & phase-beat effect |
| `08 00 B1` | 0 | 1 | `TABLE` | `DESC` (TX2) | Direct V11 vs V13 | `+0.17 pp` `[-4.84, +5.13]` | `+57.64 ms` `[+6.03, +137.84]` | Includes 929 ms non-touch outlier & `RX_step` imbalance |
| `08 00 8E` | 0 | 2 | `TABLE` | `ASC` | Direct V11 vs V13 | `+1.52 pp` `[-1.57, +5.01]` | `+40.83 ms` `[+6.24, +80.25]` | Both sessions clean; V13 slower at RX steps 2 & 3 |
| `08 00 92` | 4 | 2 | `TABLE` | `ASC` (TX1) | Direct V11 vs V13 | `-0.12 pp` `[-3.48, +3.27]` | `+16.53 ms` `[-11.75, +45.87]` | Stock TX1 identity; V13 slower at RX steps 1 & 2 |
| `09 00 91` | 4 | 2 | `TABLE` | `ASC` | Direct V11 vs V13 (HOPDIAG 3.4) | `+4.18 pp` `[+0.49, +7.89]` | `+26.30 ms` `[-9.79, +61.82]` | Steady-state `p=0.040` fails Holm (`0.950`); V13 slower in recovery |
| Row 3 (`D1`) | 3 | 1 | `TABLE` | `DESC` | **Direct Interleaved Live-Switch** | `-1.05 pp` `[-4.35, +2.00]` | Not tested | Best steady-state design (`n=4` pairs); underpowered for equivalence |
| `08 00 93` | 0 | 3 | `TABLE` | `REV` | Non-V13 (`REV` untested) | `REV` missing | `REV` missing | Only TABLE/ASC/DESC run |
| `08 00 97` | 4 | 3 | `TABLE` | `REV` | Non-V13 (`REV` untested) | `REV` missing | `REV` missing | Only TABLE/ASC/DESC run; 11 trials touch-flagged |
| `08 05 92` | 4 | 3 | `TABLE` | `REV` | Non-V13 (`REV` untested) | `REV` missing | `REV` missing | Only TABLE/ASC/DESC run |

---

## 3. Preserved Preregistered Verdicts vs. Exploratory Findings & Unmeasured Claims

| Topic | Status Label | Verdict |
|---|---|---|
| Receiver `uint8(id0+id1+id2) % 5` row rule & `sum & 3` recovery cycle | **Preregistered / Final (preserved)** | Confirmed as receiver recovery behavior; does not imply RF performance superiority of V13. |
| Dec 15 A/B steady-state telemetry (`TABLE` vs `ASC`) | **Preregistered (preserved)** | Indistinguishable at rest and with sticks; A-B-B drift unchecked. |
| Dec 17 Timing Calibration (`W520/P95/D600/R700`, `C=1` hop-distance independence) | **Measured (preserved)** | Retained; 0/134,000 W520 misses; 8 µs split is SPI `RF_CH` write, not hop distance. |
| Production V13 vs PR #1231 identical SEND path (~18–20 µs margin at W520) | **Derived (preserved)** | ARM emulator result; not measured on hardware. |
| HOPDIAG 3.4.1 `E2` valid blackouts (24–95 ms) | **Preregistered (preserved)** | Receiver steps increase with gap; frozen vs advancing unseparated; `TABLE` only. |
| Retain-one `(RX_step, TX_pos)` phase-beating penalty for matched traversal | **Exploratory (new)** | Survives Holm correction at RX steps 2–3 in bench retain-one geometry; needs random-phase test before generalizing. |
| Production V13 bench validation, selector-3 (`REV`) on-air test, control/servo acceptance, flight dropouts | **Unmeasured / Missing** | Zero data collected; no claims permitted. |
