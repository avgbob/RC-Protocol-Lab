# Independent, Adversarial RF Performance Audit: SAYZON F35 / SGF22 V11 vs. V13

**Date:** 2026-12-17  
**Base repository commit:** `792be49b` (`avgbob/RC-Protocol-Lab`)  
**Firmware commits audited (read-only):**
- **V11:** `7c1116f9496b3a83a8c61e90e96d82eb38143a68` (`avgbob/DIY-Multiprotocol-TX-Module`)
- **V13:** `a49be5fcf30322ef375db9db7283000396c45c14` (`avgbob/DIY-Multiprotocol-TX-Module`)

**Epistemic stance:** Mathematical validation of the modulo-4 identity-derived traversal rule (`row = sum % 5`, `order = sum & 3`) does **not** constitute experimental evidence of improved RF link performance. This audit independently challenges V13 against V11 across every available raw log in `RC-Protocol-Lab`, actively testing whether V13 could be neutral, unestablished, or worse.

---

## Direct Verdict

| Question | Direct Verdict |
|---|---|
| **1. Is there evidence V13 improves the RF link?** | **No.** Across all controlled same-identity, same-row datasets (Dec 17 `D1-order-jump`, Dec 15 A/B bridge, and HOPDIAG 3.3/3.4 steady-state and retain-one campaigns), there is no statistically defensible evidence that V13 improves steady-state telemetry reception, burst stability, or reacquisition latency over V11. |
| **2. Is there evidence V13 makes the RF link worse?** | **Exploratory evidence of slower bench retain-one recovery; no confirmed steady-state degradation.** In HOPDIAG 3.3/3.4 retain-one recovery (non-anchor kept channels), V13's matched traversal was slower than V11 (`TABLE`) on **4 of 4** direct V11-vs-V13 identities (step-balanced pooled diff **+24.8 ms**, 95% CI `[+11.2, +38.5] ms`, sign-flip `p = 0.125`), and the worst recorded non-touch outage (**929.0 ms**, 234 slots) occurred under V13's exact stock order (`08 00 B1 DESC`). Exploratory phase analysis across all 8 multi-order identities shows that matching `TX_pos == RX_step` was slower at RX steps 1, 2, and 3 (**+13.1 ms**, **+22.6 ms** [Holm `p = 0.017`], and **+32.4 ms** [Holm `p = 0.028`]). Because this arises from the deterministic retain-one cut-start phase interacting with the receiver's ~24–32 ms anchor-loss timeout, it is **exploratory** and does not prove outdoor flight degradation—but it refutes any assumption that matching traversal automatically improves recovery. |
| **3. Are V11 and V13 demonstrably equivalent?** | **No.** **0 of 29** tested comparisons in `PAIRED_TRAVERSAL_COMPARISONS.csv` pass equivalence testing (`+/-3.0 pp` for anchor-normalized reply rate; `+/-16.0 ms` for recovery latency). Existing controlled comparisons are either underpowered (`D1-order-jump`: `n = 4` pairs, diff `-1.05 pp`, 95% CI `[-4.35, +2.00] pp`), confounded by A-B-B drift (Dec 15 A/B), or sequential-block rather than interleaved (HOPDIAG 3.3/3.4). |
| **4. Does traversal matter primarily during reacquisition?** | **Partially supported as a mechanism, but not as an advantage for V13.** Steady-state anchor-normalized reply rates show no consistent traversal effect beyond ~2–4 pp session drift (negative control `2F 00 3D` spread: `-2.01 pp` to `-3.70 pp`). During forced retain-one reacquisition, the receiver follows its own internal `sum & 3` recovery cycle regardless of TX order; TX traversal order only shifts the slot-phase arrival of the kept channel relative to the receiver's scan steps. |
| **5. What remains unmeasured?** | (a) Production `F35_V13_*.bin` bench validation (0 runs collected); (b) powered interleaved W520 V11-vs-V13 calibration across selectors `0, 1, 2, 3`; (c) **selector 3 (`REV` / `1423`)** on-air transmission (never transmitted in any bench experiment); (d) **TX→RX control/servo acceptance** and per-channel control continuity (all bench metrics are RX→TX anchor telemetry only); (e) controlled blackouts (`E2`) under non-TABLE orders; (f) real-world range and flight dropouts. |
| **6. Is another bench experiment justified?** | **Yes—one minimal, prospectively registered bench confirmation experiment is justified** if equivalence or non-inferiority between V11 and V13 is required before recommending V13 over V11. It requires **zero firmware changes**, using existing `f35cal 4` (or `HOPDIAG 3.4.1`) live order switching without rebinding across 1 negative control (`sum & 3 = 0`) and 2–3 non-trivial identities (`sum & 3 = 1, 2, 3`). See `MINIMUM_CONFIRMATION_EXPERIMENT.md`. |

---

## 1. Independent Implementation Verification (V11 vs. V13)

### 1.1 Source & Binary Diff Verification
An independent `git diff` between V11 (`7c1116f9`) and V13 (`a49be5fc`) in `avgbob/DIY-Multiprotocol-TX-Module` confirms that only **one** firmware source file changed: `Multiprotocol/SGF22_nrf24l01.ino` (+16 / -1 lines, plus 2 documentation lines in `Protocols_Details.md` and non-firmware host/build tools under `docs/F35_V13/` and `tools/f35_v13_*`).

- **What changed:** `F35_initialize_identity()` replaced `SGF22_set_hops(rx_tx_addr[1], rx_tx_addr[3])` with `F35_set_hops()`. Because `F35_initialize_identity()` unconditionally sets `rx_tx_addr[2] = 0`, V13's 8-bit sum `rx_tx_addr[1] + rx_tx_addr[2] + rx_tx_addr[3]` selects the **exact same frequency row** (`sum % 5`) as V11 for all module-generated identities, and then permutes `hopping_frequency[0..3]` according to `order[sum & 3]`:
  - `sum & 3 == 0`: `{0, 1, 2, 3}` (`1324`, **identical to V11** — 25% of all 8-bit sums)
  - `sum & 3 == 1`: `{0, 3, 1, 2}` (`1432`, descending from index 0)
  - `sum & 3 == 2`: `{0, 2, 1, 3}` (`1234`, ascending)
  - `sum & 3 == 3`: `{0, 3, 2, 1}` (`1423`, table-reversed from index 0)
  Note that `hopping_frequency[0]` is **always** `row[0]` (the lowest channel) in both V11 and V13.
- **What did NOT change:** `F35_callback()`, `F35_send_control()`, `F35_build_control_packet()`, `F35_process_status()`, `F35_start_flight()`, `SGF22_RF_init()`, all timing constants (`W=520`, `P=95`, `D=600`, `R=700`, `T=3970 us`), and all `XN297_*` driver calls are byte-for-byte identical. Normalized disassembly (`docs/F35_V13/results/FUNCTION_DIFF_V11_V13.txt`) confirms only `SGF22_init()` changed (+52 bytes, 324 → 376 B) across AETR, RETA, and TAER builds.

### 1.2 Software Execution Overhead vs. Physical RF / Receiver Mechanisms
- **Runtime software overhead: Zero [Measured + Derived].** Because `F35_set_hops()` executes once at initialization and writes the permuted channels into `hopping_frequency[0..3]`, `F35_send_control()` executes the exact same indexed lookup `hopping_frequency[(packet_count >> 1) & 3]` in both builds. The timing calibration package (`research/F35_TIMING_CALIBRATION_20261217/`, commit `792be49b`) provides **derived** ARM processor emulator evidence (`analysis/output/send_path_model.txt`) that production V13 and the PR #1231 build execute identical SEND code paths (~300 fewer instructions than calibration build `r6`, corresponding to an estimated ~18–20 µs margin at W520; **explicitly derived, not measured on hardware**).
- **RF hop-distance / PLL settling ruled out [Measured].** In the Dec 15 A/B addendum, a 1 µs mean TX-done difference (529 vs 528 µs) was speculated to reflect frequency step size. Commit `792be49b` (`REPORT.md` §1, `D1-order-jump`, `D3-launch`) directly falsifies that hypothesis: rewriting an *unchanged* channel on second packets (`C=1`) shifts launch by the exact same **8 µs** (179 → 187 µs) and moves the completion edge onto the first-packet edge to the microsecond, while `D1-order-jump` shows identical completion edges between V13 (`21-68-52-36`, jumps +47/-16/-16/-15) and V11 (`21-52-36-68`, jumps +31/-16/+32/-47): **504–505 → 508 µs** (first packet) and **496 → 500 µs** (second packet). SPI `RF_CH` register-write overhead accounts for the entire 8 µs split; PLL step distance contributes no measurable timing difference.
- **Remaining physical / protocol mechanisms by which traversal order *could* still affect receiver behavior:**
  1. **Reacquisition phase-beating:** When the receiver loses its anchor channel and steps through its internal `sum & 3` recovery cycle (~24–32 ms per dwell), the relative phase between TX channel arrival and RX scan transitions can either catch the receiver immediately or miss it by a few milliseconds, adding a full 31.76 ms tour.
  2. **Adjacent-channel / band-edge interference exposure:** Changing channel adjacency changes which channels immediately precede/follow the anchor dwell, though each channel is still visited for 7.94 ms every 31.76 ms.
  3. **Unobserved multi-channel control acceptance:** If the receiver accepts control packets on non-anchor channels only in a specific sequence (untested), traversal order could alter control cadence without changing single-anchor telemetry.

---

## 2. Complete Dataset Inventory & Eligibility

Full machine-readable inventory is in `DATASET_INVENTORY.csv` (16 dataset groups covering all committed logs from Dec 14, Dec 15, and Dec 17, plus 4 explicitly documented missing datasets).

- **Datasets genuinely permitting isolated same-identity, same-row traversal comparisons:**
  1. **`DEC17_CAL4_D1_ORDER_JUMP` (YES — strongest steady-state design):** 4 interleaved pairs (8 runs × 2,000 slots = 16,000 slots, 0 excluded) on Row 3 switching live without rebinding between V13 (`21-68-52-36`, `O=0`) and V11 (`21-52-36-68`, `O=1`). Caveat: small `n = 4` pairs, run in W492 sweep mode.
  2. **`DEC15_AB_BRIDGE` (PARTIAL):** 130 runs (1.3M slots) on Row 3 (`...B4`), Build A (`TABLE`) vs Build B (`ASC`). Caveats: A-B-B design (final `V4A` omitted, drift unchecked), full 3-byte ID unrecorded (unknown whether `ASC` is V13's order for `...B4`), and Phase-3 operator procedure changed between V1A and V2B/V3B.
  3. **`HOPDIAG33_MULTIORDER_CAMPAIGN` & `HOPDIAG34_MULTIORDER_RETAINONE` (YES, with sequential-block caveat):** 8 identities tested under `TABLE`, `ASC`, and `DESC` on the exact same identity and row (**4 direct V11-vs-V13 pairs**: `08 00 B1`, `08 00 8E`, `08 00 92`, `09 00 91`; **1 identical-traversal negative control**: `2F 00 3D`; **3 non-V13 comparisons**: `08 00 93`, `08 00 97`, `08 05 92`). Yields 570 pre-cut steady-state windows and 420 clean non-anchor retain-one recovery trials. Caveat: orders were run in sequential sessions rather than interleaved within-session, and selector-3 (`REV`) was never transmitted.
- **Datasets that do NOT permit isolated traversal comparisons:** Dec 14 `f35cal 3` (232 runs: 186 included, 46 excluded; 68,000 included W520 slots, 0 misses — `TABLE` only), Dec 17 `f35cal 4` non-D1 timing runs (191 other runs; 71/199 total Dec 17 runs excluded under documented rules; 134,000 total W520 slots, 0 misses), HOPDIAG 3.1/3.2 (`TABLE` only; Mode X `X_NONE`), HOPDIAG 3.4 `EXP4` blackouts (72/72 frozen-gap trials invalid due to TX timeout; `TABLE` only), HOPDIAG 3.4.1 `E1`/`E2` blackouts and row tests (`TABLE` only), Stock TX1/TX2 captures (TX-only), and Upstream SGF22 tolerance census (qualitative functional reports).
- **Explicitly missing datasets:** (1) Production `F35_V13_*.bin` bench validation; (2) Powered W520 V11-vs-V13 calibration across selectors 0–3; (3) Any on-air transmission of selector 3 (`REV` / `1423`); (4) Per-channel control/servo acceptance and flight tests.

---

## 3. Reconstructed Link-Quality Measurements

All metrics were recomputed directly from raw logs by `scripts/analyze_v11_v13_rf_audit.py` (full output in `audit_metrics_summary.json` and `PAIRED_TRAVERSAL_COMPARISONS.csv`):

- **Overall vs. Anchor-Normalized Reply Rate:** Across all steady-state datasets, overall reply rates cluster at **17.5–21.8%** solely because the receiver replies on **one** anchor channel (~25% of slots); non-anchor silence is expected protocol behavior, not RF loss. Anchor-normalized reply rates cluster at **70–87%** at rest and **98–100%** with active stick input (Dec 15 A/B `p5`: Build A **98.68%** vs Build B **98.12–98.60%**).
- **Empty vs. Status Replies:** Status (`S`) share is stable at **51.4–57.4%** across all identities and traversal orders; no traversal-dependent shift is observed.
- **Reply PID Continuity (mod-4):** Across all 570 HOPDIAG 3.3/3.4 steady-state pre-cut windows, consecutive anchor replies advance by `+1 mod 4` **100.0%** of the time under every traversal order (`TABLE`, `ASC`, `DESC`). Because reply PIDs are 2-bit modulo-4 counters, drops of exact multiples of 4 replies are unobservable from PID alone and are tracked via slot-level missed anchor opportunities instead.
- **First vs. Second Packet of Dwell Pair:** In both Dec 15 A/B (Build A: **87.57%** vs **87.13%**; Build B: **88.90%** vs **88.76%**) and HOPDIAG 3.3/3.4 pre-cut windows (within ±1.5 pp across all orders), first and second packets within each 2-slot dwell perform identically.
- **Bad CRC, TX Timeouts, Timing Overruns:** Zero TX timeouts in steady-state HOPDIAG 3.3/3.4, Dec 15 A/B (0/130 runs), and Dec 17 `D1-order-jump` (0/8 runs). Bad CRC counts in Dec 15 A/B are ~0.1–0.2% of windows (Build A vs B indistinguishable). In HOPDIAG 3.4 `EXP4`, 72/72 frozen-gap trials hit `R_TXTO` (invalidated); in HOPDIAG 3.4.1 `E2`, 27/27 trials completed with 0 TX timeouts (`L_tx_complete = 1` on all 18 frozen gaps).
- **Burst Losses, Outages, Anchor Migrations & Recovery:** Analyzed in detail in `BURST_LOSS_AND_RECOVERY_ANALYSIS.md`.

---

## 4. Competing Hypotheses & 5. Negative Controls

Full structured scoring is in `RECEIVER_PERFORMANCE_EVIDENCE_MATRIX.md`. Summary:

- **Negative Control (`2F 00 3D`, row 3, `sum & 3 = 0` → V11 == V13 == `TABLE`):**
  - Steady-state anchor-normalized reply rate: `TABLE` **69.9%** vs `ASC` **71.9%** (`-2.01 pp`, 95% CI `[-13.80, +9.59]`) vs `DESC` **73.6%** (`-3.70 pp`, 95% CI `[-15.22, +7.89]`).
  - Retain-one non-anchor first-reply latency: `TABLE` mean **107.7 ms** (med 87.3 ms) vs `ASC` **105.8 ms** (`+1.99 ms`) vs `DESC` **77.3 ms** (`+30.50 ms`, 95% CI `[+0.11, +61.38]`).
  - **Calibration of noise floor:** Differences of **±2–4 pp** in sequential-block steady-state reply rate and **±15–30 ms** in unstratified retain-one latency occur even when comparing `TABLE` (where V11 == V13) against mismatched orders—setting the empirical drift/confounding floor against which V13 claims must be judged.
- **Hypothesis Verdict:**
  - **H0 (No measurable steady-state effect):** Consistent with steady-state data, but **equivalence is NOT established** (0/29 comparisons within margin).
  - **H1 (V13 improves performance):** **Not supported** by any controlled dataset. The only nominally significant positive steady-state result (`09 00 91`, `+4.18 pp`, `p = 0.040`) fails multiple-comparison correction (Holm `p = 0.950`, FDR `p = 0.152`) and lies within the negative-control drift envelope; Dec 15 `p3_init` (`+7.14 pp`, Holm `p = 0.006`) is explicitly confounded by a documented Phase-3 operator procedure change.
  - **H2 (V13 worsens performance under some conditions):** **Exploratory support in bench retain-one recovery** (4/4 direct IDs slower under V13, step-balanced `+24.8 ms`; `TX_pos == RX_step` slower at steps 2 & 3 after Holm correction), plausibly driven by fixed cut-start phase beating against the RX's ~24–32 ms timeout. Not demonstrated in steady state or random-phase fades.
  - **H3 (Traversal primarily affects recovery):** **Supported mechanistically**, because steady-state reception is anchor-gated while forced recovery depends on RX scan timing interacting with TX slot phase—but the effect in retain-one did **not** favor V13.
  - **H4 (Physical frequency, geometry, activation, instrumentation, acquisition history dominate):** **Strongly supported.** Active stick motion shifts reply rate by **+13–15 pp** (85% → 99%); physical weak channels (15–21, 49) and anchor-history `RX_step` imbalance shift recovery latency by **30–60 ms**—dwarfing any steady-state traversal effect.

---

## 6. Statistical Integrity Summary

All 29 comparisons in `PAIRED_TRAVERSAL_COMPARISONS.csv` were evaluated at the **run, pair, trial, or identity-mean level** (never treating correlated packets as independent Bernoulli trials), with 5,000-resample paired/unpaired bootstrap 95% CIs, exact sign-flip or permutation p-values, **Holm-Bonferroni** and **Benjamini-Hochberg FDR** corrections, and conservative TOST equivalence checks (`+/-3.0 pp` steady state; `+/-16.0 ms` recovery):

| Comparison | Arm A vs. Arm B | Diff (A - B) | 95% CI | Raw p | Holm p | BH-FDR p | Equivalence Verdict |
|---|---|---:|---|---:|---:|---:|---|
| `D1-order-jump` (4 interleaved pairs) | V13 DESC vs V11 TABLE | `-1.05 pp` | `[-4.35, +2.00]` | 0.7500 | 1.0000 | 0.9783 | Inconclusive (not equiv.) |
| HOPDIAG steady-state pooled (4 direct IDs) | V13 vs V11 TABLE | `+1.44 pp` | `[+0.02, +3.18]` | 0.2500 | 1.0000 | 0.5000 | Not equiv. (`n=4` IDs) |
| HOPDIAG retain-one step-balanced (4 direct IDs) | V13 vs V11 TABLE | `+24.84 ms` | `[+11.21, +38.48]` | 0.1250 | 1.0000 | 0.3125 | Not equiv. (V13 slower) |
| Exploratory `RX_step=1`: `TX_pos==1` vs `!=1` | Matched vs Mismatched | `+13.07 ms` | `[+3.87, +25.26]` | 0.0154 | 0.4157 | 0.1155 | Exploratory (slower) |
| Exploratory `RX_step=2`: `TX_pos==2` vs `!=2` | Matched vs Mismatched | `+22.63 ms` | `[+10.90, +35.18]` | 0.0006 | **0.0174** | **0.0090** | Exploratory (slower) |
| Exploratory `RX_step=3`: `TX_pos==3` vs `!=3` | Matched vs Mismatched | `+32.43 ms` | `[+5.74, +77.13]` | 0.0010 | **0.0280** | **0.0100** | Exploratory (slower) |

Original preregistered verdicts (Dec 15 A/B: indistinguishable steady-state telemetry; HOPDIAG 3.3/3.4: receiver follows fixed `sum & 3` internal cycle; HOPDIAG 3.4.1 E2: blackout steps increase with gap length, frozen vs advancing unseparated; Dec 17 calibration: W520/P95/D600/R700 retained) are **preserved unchanged**. All new cross-order performance comparisons and the `(RX_step, TX_pos)` phase-beating pattern are explicitly labeled **exploratory**.

---

## 7. Challenging the Telemetry Assumption

**Telemetry reception ≠ control reception.** Every quantitative metric in `RC-Protocol-Lab` measures **RX→TX telemetry replies** on the receiver's single active anchor channel (confirmed by Mode X `X_NONE`: replies occur only when `tx == rx == anchor`). Three distinct failure modes break any assumption that telemetry rate proxies control quality:

1. **Aircraft-side reply gating:** In Dec 15 A/B, resting hands-off anchor reply rate is ~85%, jumping to **98–100%** as soon as sticks move, with CRC-bad counts <0.2%. The aircraft itself chooses not to transmit ~15% of resting replies; telemetry rate reflects receiver reply scheduling as much as RF link quality.
2. **Opposite-direction asymmetry (V11 better control / V13 better telemetry, or vice versa):**
   - If the receiver accepts TX→RX control packets on **all 4 channels** (or hops rapidly across channels for control while only replying on one anchor), then a traversal order with slightly worse anchor telemetry could still deliver identical or better control continuity.
   - Conversely, if the receiver only accepts control on its current dwell channel and during fade recovery steps through its `sum & 3` cycle, **telemetry-only bench tests cannot tell whether control resumes on the first received control packet or only after telemetry lock**, nor whether a 31.76 ms phase-beat penalty in retain-one telemetry translates to a perceptible servo glitch.
3. **No flight or per-channel control claims:** No servo-output latency, control-acceptance matrix, or outdoor range/flight test exists for V13 vs V11. Any claim of flight-performance improvement is unsupported.

---

## 8. Minimum Decisive Confirmation Experiment

See `MINIMUM_CONFIRMATION_EXPERIMENT.md` for the complete prospectively declared protocol using existing `f35cal 4` (or `HOPDIAG 3.4.1`) USB firmware with zero firmware changes: same identity/row, live V11/V13 switching without rebinding, randomized interleaved blocks, `sum & 3 = 0` negative control, randomized-phase short interruptions, and explicit TOST equivalence margins.

---

## 9. Reproducibility

All tables and statistics in this audit regenerate cleanly from the committed repository with zero external paths:
```bash
python3 research/V11_V13_RF_PERFORMANCE_AUDIT/scripts/analyze_v11_v13_rf_audit.py
```
