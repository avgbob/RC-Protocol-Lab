# Recovery Phase-Bias Audit & Statistical Re-Examination (V11 vs. V13)

- **Follow-up to:** Commit `ad909980f6721ed37c13cec6f2ad332f129f02f8` (preserved untouched)
- **Branch:** `research/v11-v13-rf-performance-audit-20261217`
- **Reproducible scripts:** `scripts/analyze_recovery_phase_bias.py`, `scripts/simulate_counterfactual_recovery.py`
- **Companion outputs:** `RECOVERY_EFFECT_SENSITIVITY.csv`, `COUNTERFACTUAL_RECOVERY_MODEL.md`, `NEGATIVE_CONTROL_REASSESSMENT.md`, `MINIMAL_BENCH_CONFIRMATION_R2.md`

---

## Executive Summary & Practical Engineering Verdict

1. **Exact cut-phase reconstruction (456/456 trials):** Raw per-slot `W` records from HOPDIAG 3.3 (`raw_20261217_123617.log`) and HOPDIAG 3.4 (`raw_20261217_144341.log`) confirm that **100% (456/456)** of `S_MEAS` suppression windows began deterministically at tour slot `pos == 0` (`hopping_frequency[0]`, the lowest frequency in each row), exactly as coded in `F35_hopdiag_core.h` (`C.pos == 7 -> enter(S_MEAS)` in 3.3; `C.sr_phase = 0` in 3.4).
2. **The mechanism behind the ~16–25 ms V13 recovery gap is *not* merely `cut_phase = 0` — it is a beat-frequency phase-comb interaction between the TX tour period (`T_tour = 31.76 ms`) and the receiver's internal timeout/scan-dwell period (`T_loss ≈ 42 ms, T_dwell ≈ 41 ms`):**
   - Measuring from the **last transmitted anchor packet** (`last_anc_tx`, the last possible accepted anchor control packet — explicitly distinguished from the last observed telemetry reply `last_anc_rep`) exposes the exact receiver timing law across all 9 `(rx_step, tx_pos)` cells to within **0.4–3.1 ms** (less than 1 single `3.97 ms` slot).
   - Because the receiver waits `T_loss ≈ 42 ms` before stepping to `rx_step = 1` and then dwells `T_dwell ≈ 41 ms` per channel (`~9–10 ms` longer than one `31.76 ms` TX tour), a **co-rotating** transmitter (`tx_pos == rx_step`, which is 100% of V13 trials) transmits on channel `k = 1` at `35.73 ms` — **just *before* the receiver arrives at `~42 ms`** — missing the window and waiting an entire `31.76 ms` tour until `67.49 ms` (observed median: **`67.5 ms`**). The same edge-miss repeats at `rx_step = 2` (`75.43 ms` vs. `~83 ms` → observed median **`107.2 ms`**) and `rx_step = 3` (`115.13 ms` vs. `~124 ms` → observed median **`146.9 ms`**).
   - By contrast, when `tx_pos != rx_step` (2 of 3 steps under V11 `TABLE`), the transmitter visits the retained channel at `43.67 ms` or `51.61 ms` (`rx_step = 1`), **just *after* the receiver arrives**, catching the channel one full tour earlier.
3. **Statistical fragility of the original `+24.8 ms` headline:**
   - Removing **only the single `929.0 ms` tail outage** on `08 00 B1 DESC` drops the identity-level mean gap from **`+24.84 ms`** to **`+15.42 ms`** (exact Student-`t` 95% CI **`[-3.41, +34.24] ms`**, crossing zero; exact sign-flip `p = 0.1250`).
   - The step-balanced **median** difference is **`+16.21 ms`** (from `cut_i`) / **`+16.87 ms`** (from `last_anc_tx`), closely matching the out-of-sample physical model prediction of **`+12.22 ms`** `[Simulated]`.
   - Measured from the **last observed anchor telemetry reply** (`last_anc_rep`) without the single `929 ms` outlier, the mean difference shrinks to **`+8.55 ms`** (`t` 95% CI `[-13.71, +30.80] ms`, sign-flip `p = 0.3750`).
   - Why the original bootstrap CI `[+11.2, +38.5] ms` excluded zero while exact sign-flip `p = 0.125`: with only `n = 4` independent identities where all 4 point estimates are positive (`+16.5, +26.3, +40.8, +57.6 ms`), **every** bootstrap resample of 4 positive numbers is strictly positive (forcing the percentile CI above zero regardless of true small-sample coverage!), whereas the **minimum possible** two-sided exact sign-flip `p`-value for `n = 4` is `2 / 2^4 = 0.1250`, and the exact Student-`t` (`df = 3`, `t_0.975 = 3.182`) 95% CI is **`[-1.26, +50.95] ms`**, which **includes zero**.
4. **Practical Engineering Verdict (A / B / C / D): Option `C` — V13 and V11 have different phase-dependent strengths and weaknesses.**
   - **Why `C` (and not `A`, `B`, or `D`):**
     - **Not `A` (blanket receiver-performance disadvantage):** In steady-state flight (`D1-order-jump`), V11 and V13 are indistinguishable (`-1.05 pp`, `p = 0.750`). Under **full RF blackouts**, the modeled recovery difference vanishes completely (**`-0.34 ms`** `[Simulated]`). Furthermore, the timeout/dwell sensitivity sweep shows the sign of `V13 - V11` **flips negative** (favoring V13 by `-5.2` to `-6.3 ms` `[Simulated]`) if receiver `T_loss / T_dwell` is `28–38.5 ms` instead of `41–42 ms`.
     - **Not `B` (purely an artifact of HOPDIAG's `cut_phase = 0` schedule):** Randomizing `cut_phase` uniformly across all 8 tour slots (`0..7`) only changes the simulated retain-one gap by `0.58 ms` (`+7.49 ms -> +6.91 ms` `[Simulated]`), because the beat-frequency comb `t_TX mod 31.76 ms` is locked to `last_anc_tx`, not to `S_MEAS` start. However, HOPDIAG's retain-one paradigm *does* specifically isolate the regime (1–3 channels suppressed while the anchor disappears cleanly) where co-rotating phase-beating is most visible.
     - **Not `D` (cannot distinguish):** Re-indexing all 415 clean non-anchor trials to `last_anc_tx` and validating out-of-sample on the 4 held-out direct identities (`MAE = 3.14 ms`) cleanly separates the mechanism from noise and explains both the median shift (`+12 to +17 ms`) and why full blackouts erase it.
   - **Is the recovered RX / factory traversal optimal for RF robustness?** **No — factory fidelity and optimal RF reacquisition are NOT synonymous.** Under `T_dwell ≈ 41 ms > T_tour = 31.76 ms`, co-rotating with the receiver (`V13 = factory order`) is actually the *slowest* of the 6 permutations on single-channel retain-one (`91.39 ms` vs. `83.75–85.59 ms` `[Simulated]`) and single-channel jamming (`49.20 ms` vs. `38.24–39.09 ms` `[Simulated]`), and a **counter-rotating** permutation (`DESC` vs. `RX = ASC`) is fastest on full blackouts (`12.27 ms` vs. `14.89 ms` `[Simulated]`). The justification for V13 is **OEM protocol fidelity** (matching the factory TX ID-to-order map with zero steady-state penalty), not superior reacquisition speed. Conversely, a `~7–16 ms` (~0.3–0.5 TX tour) median difference in a narrow retain-one failure mode that vanishes on full blackouts is **not a flight-safety defect**.

---

## 1. Per-Slot Reconstruction & Deterministic Cut-Phase Analysis

### 1.1 Firmware Source Verification
Inspection of `research/F35_SGF22_FINAL_20261217/` confirms deterministic cut start at tour slot `pos == 0`:
- **HOPDIAG 3.3 (`F35_hopdiag_core.h` L1201):** `if(C.slot_in_state >= settle_slots() && C.pos == 7) { ... enter(S_MEAS); }` — `S_MEAS` always enters on the next slot, `pos == 0`.
- **HOPDIAG 3.4 / 3.4.1 (`F35_hopdiag_core.h` L887, L956):** Default `C.sr_phase = 0`, with suppression gated on `C.slot_in_state >= C.sr_phase && C.slot_in_state < C.sr_phase + C.sr_cutlen`.

### 1.2 Empirical Slot-Mod-8 Verification Across All 456 Trials
Running `scripts/analyze_recovery_phase_bias.py` over raw `W` records across all 8 multi-order identities (`456` total retain-one trials; `415` non-anchor trials; `0` censored non-anchor trials):
- **`S_MEAS` start slot mod 8:** `{0: 456}` (**100.0%** at `pos == 0`).
- **First suppressed (`'S'`) slot mod 8:** `{0: 342, 2: 114}` (exactly 3/4 at `pos = 0` when `kept != dom_ord[0]`, and 1/4 at `pos = 2` when `kept == dom_ord[0]`, because slots `0,1` transmit the retained lowest channel before suppression begins on slot `2`).
- **Pre-cut lag (`meas_i - last_anc_tx_i`):** Because `init_anchor` occupies slots `(2*anc_idx_tx, 2*anc_idx_tx + 1)`, the elapsed time from the **last transmitted anchor packet** to `S_MEAS` start is `(7 - 2*anc_idx_tx) * 3.97 ms ∈ {3.97, 11.91, 19.85, 27.79} ms`. Across the 4 direct V11-vs-V13 identities, the mean pre-cut lag was nearly balanced (**`14.93 ms`** V13 vs. **`14.10 ms`** V11, difference `+0.83 ms`), showing that pre-cut lag imbalance explains `< 1 ms` of the gap.

### 1.3 Re-Indexing to the Last Possible Accepted Anchor Control Packet (`last_anc_tx`)
Crucially, the **last observed telemetry reply** (`last_anc_rep`) does *not* necessarily mark the last accepted control packet: downlink telemetry can drop while the uplink control packet still resets the receiver's anchor-loss timer. Re-indexing all `415` clean non-anchor trials to `last_anc_tx` reveals the exact `3 × 3` `(rx_step, tx_pos)` comb structure:

| `(rx_step, tx_pos)` | `n` | `opp0` from `last_anc_tx` (ms) | TX comb `t_TX(m)` from `last_anc_tx` (ms) | Legacy `t_from_cut` med / mean (ms) | **`t_from_last_anc_tx` med / mean (ms)** | `t_from_last_anc_rep` med (ms) |
|---|---:|---:|---|---:|---:|---:|
| `rx1, tx1` *(V13)* | 36 | 35.7 | 3.97, **35.73**, **67.49**, 99.25 | 47.6 / 52.3 | **67.5** / 69.9 | 75.4 |
| `rx1, tx2` | 35 | 11.9 | 11.91, **43.67**, 75.43, 107.19 | 23.8 / 29.6 | **43.7** / 45.6 | 51.6 |
| `rx1, tx3` | 76 | 19.9 | 19.85, **51.61**, 83.37, 115.13 | 39.7 / 43.6 | **51.6** / 59.5 | 59.6 |
| `rx2, tx1` | 29 | 35.7 | 35.73, 67.49, **99.25**, 131.01 | 87.3 / 93.1 | **99.2** / 110.5 | 107.2 |
| `rx2, tx2` *(V13)* | 77 | 11.9 | 11.91, 43.67, **75.43**, **107.19** | 87.3 / 105.1 | **107.2** / 122.2 | 115.1 |
| `rx2, tx3` | 35 | 19.9 | 19.85, 51.61, **83.37**, 115.13 | 71.5 / 73.7 | **83.4** / 88.6 | 91.3 |
| `rx3, tx1` | 55 | 35.7 | 35.73, 67.49, 99.25, **131.01** | 119.1 / 118.9 | **131.0** / 135.6 | 139.0 |
| `rx3, tx2` | 32 | 27.8 | 11.91, 43.67, 75.43, 107.19, **138.95** | 119.1 / 127.9 | **138.9** / 145.3 | 146.9 |
| `rx3, tx3` *(V13)* | 40 | 19.9 | 19.85, 51.61, 83.37, **115.13**, **146.89** | 135.0 / 154.6 | **146.9** / 171.9 | 154.8 |

**Every single median in all 9 cells lands to `0.0 ms` on an exact TX comb line** `(2*tx_pos - 1)*3.97 + m*31.76 ms`, and every diagonal cell (`rx_step == tx_pos`, i.e., V13) misses the earlier comb line (`35.73 ms`, `75.43 ms`, `115.13 ms`) because the receiver's entry times `~42 ms`, `~83 ms`, `~124 ms` fall just *after* those slots.

---

## 2. Challenging the Original `+24.8 ms` Statistical Result

Full sensitivity outputs are recorded in `RECOVERY_EFFECT_SENSITIVITY.csv` (22 specifications). Key findings:

### 2.1 Why the Original Bootstrap 95% CI Excluded Zero While Sign-Flip `p = 0.125`
- With `n = 4` independent identities (`08 00 B1`, `08 00 8E`, `08 00 92`, `09 00 91`), all 4 paired differences were positive.
- In a **nonparametric percentile bootstrap** on 4 strictly positive numbers, **100% of resamples** have a positive mean, so the 2.5th percentile is bounded below by the smallest of the 4 observations (`+11.2 ms`) and *mechanically cannot cross zero* — severely understating small-sample uncertainty at `n = 4`.
- By contrast, the **exact two-sided sign-flip permutation test** for `n = 4` has minimum achievable `p = 2 / 2^4 = 0.1250`, and the **exact Student-`t` 95% CI** (`df = 3`, `t_0.975 = 3.182`) is **`[-1.26, +50.95] ms`**, which **includes zero**.

### 2.2 Sensitivity to Outliers, Time Origin, Clustering, and Coverage
| Specification (`RECOVERY_EFFECT_SENSITIVITY.csv`) | Cluster Unit | Diff `V13 - V11` (ms) | Boot 95% CI (ms) | Exact `t` 95% CI (ms) | Exact `p` | Medians V13 / V11 (ms) | RMST@250 ms V13 / V11 |
|---|---|---:|---|---|---:|---:|---:|
| Legacy `t_from_cut` (all clean) | Identity (`n=4`) | `+24.84` | `[+11.21, +38.48]` | `[-1.26, +50.95]` | `0.1250` | 103.2 / 71.5 | 108.5 / 89.2 |
| Legacy `t_from_cut` (**excl. 929 ms outlier**) | Identity (`n=4`) | `+15.42` | `[+7.66, +27.38]` | `[-3.41, +34.24]` | `0.1250` | 103.2 / 71.5 | 107.0 / 89.2 |
| Legacy `t_from_cut` (excl. `>250 ms` tail) | Identity (`n=4`) | `+13.03` | `[+7.66, +20.24]` | `[+1.56, +24.51]` | `0.1250` | 103.2 / 71.5 | 105.7 / 89.2 |
| **Step-balanced MEDIANS** (`t_from_cut`) | Identity (`n=4`) | `+16.21` | `[+13.73, +18.03]` | `[+12.13, +20.29]` | `0.1250` | 103.2 / 71.5 | 108.5 / 89.2 |
| Re-indexed `t_from_last_anc_tx` (all clean) | Identity (`n=4`) | `+25.07` | `[+11.25, +38.90]` | `[-1.16, +51.31]` | `0.1250` | 107.2 / 83.4 | 120.7 / 100.7 |
| Re-indexed `t_from_last_anc_tx` (excl. 929 ms) | Identity (`n=4`) | `+15.69` | `[+7.73, +28.10]` | `[-3.93, +35.31]` | `0.1250` | 107.2 / 83.4 | 119.3 / 100.7 |
| Re-indexed `t_from_last_anc_rep` (excl. 929 ms) | Identity (`n=4`) | `+8.55` | `[-1.86, +22.12]` | `[-13.71, +30.80]` | `0.3750` | 107.2 / 99.2 | 127.0 / 118.4 |
| Session-level unpaired (`t_from_cut`) | Session (`5 vs 5`) | `+26.48` | `[+8.60, +49.69]` | — | `0.0288` | 103.2 / 71.5 | 108.5 / 89.2 |

- **Incomplete transition coverage:** Out of 12 possible ordered `(init_anc, kept)` non-anchor transitions per identity, observed coverage was incomplete across arms: `08 00 B1` (10/12 V13 vs. 11/12 V11, 9 overlap), `08 00 8E` (11/12 vs. 10/12, 9 overlap), `08 00 92` (10/12 vs. 11/12, 9 overlap), `09 00 91` (9/12 vs. 10/12, 7 overlap).
- **Censored & invalid trials preserved:** `0` of `415` non-anchor trials were censored (all recovered within the suppression window). No trials favoring either firmware were selectively excluded; all outlier-sensitivity cuts are symmetric upper-tail caps applied identically to both arms.
- **Separating adverse effect from non-equivalence:** There is *consistent mechanistic and median evidence* (`+12 to +17 ms`) of a phase-beating retain-one difference under this receiver's `~41–42 ms` timeout/dwell, while the mean-level `+24.8 ms` estimate is heavily inflated by a single `929.0 ms` outage and fails small-sample identity-clustered significance (`p = 0.125`, `t` CI includes zero). Failure to demonstrate `±16 ms` equivalence is *not* proof of a severe or universal V13 defect.

---

## 3. Production V13 Bench-Testing Evidence Verification

The operator confirmed that production V13 was bench-tested. A comprehensive search across all branches, commits, tags, release notes, and logs in both `avgbob/RC-Protocol-Lab` and `avgbob/DIY-Multiprotocol-TX-Module` establishes:
- `research/F35_TIMING_CALIBRATION_20261217/REPORT.md` (L55) records: *"Not measured: production V13 was not run on the bench in this campaign."*
- `avgbob/DIY-Multiprotocol-TX-Module` (`docs/F35_V13/RELEASE_NOTES_V13.md` at `a49be5f` and `0030585`) states: *"Bench and flight comparisons against V11 are still required."*
- No quantitative CSVs, slot logs, or RF metrics from production `F35_V13_*.bin` exist anywhere in either repository.

**Classification:** **(b) Bench testing occurred without quantitative logging preserved in the published repositories** — *not* (a) no bench testing occurred, and *not* (c) quantitative data existed in the repo and was missed.

**Transparent correction to `ad90998`:** Where the original audit (`V11_V13_RF_PERFORMANCE_AUDIT.md` and `RECEIVER_PERFORMANCE_EVIDENCE_MATRIX.md`) wrote *"0 runs (NOT COLLECTED)"* for production V13, that statement should be read strictly as **0 quantitative logged runs preserved in the repositories**, not as a claim that no qualitative/unlogged bench testing took place.
