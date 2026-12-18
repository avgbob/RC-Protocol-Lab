# Adversarial Clarification Review of Stock-Timing Audit (`d0f77d0`)

**Scope:** Targeted adversarial self-review of commit `d0f77d0b5b073b789c8e346afe444c9b96e89a9f` on branch `research/f35-stock-timing-completeness-20261217`. All earlier files from `d0f77d0` are preserved untouched; overstatements and epistemic conflations are explicitly corrected here.
**Companion artifacts:** `EVIDENCE_CLASSIFICATION_MATRIX.csv`, `scripts/audit_recovery_robustness.py`, `data/recovery_robustness_sensitivity.json`.

---

## Explicit Corrections to Overstatements in `d0f77d0`

| Prior Statement in `d0f77d0` | Adversarial Correction |
|---|---|
| Listed MPM V11/V13 `3,962 / 3,978 µs` on-air spacing alongside `[Measured]` entries | **Corrected to `DERIVED`:** `187 / 179 µs` (upload completion) and `509 / 501 µs` (TX-complete flag) are **MCU-side `MEASURED`** in `f35cal4 r6`; V11/V13 OTA spacing has never been directly measured by an RF sniffer. |
| Described HOPDIAG 3.4.1 E2b (p = 1.0) as "falsifying" sequence/PID hop phase and "refuting" free-running clocks | **Narrowed to `INFERRED / PARTIALLY CONSTRAINED`:** E2b (n = 18 matched trials) rules out *large* step shifts (>=1 step), not small or conditional effects; hybrid clocks and unacknowledged control packets remain only partially constrained. |
| Described single-channel TX1/TX2 scans as "strong evidence of absence of adaptation" | **Narrowed to `MEASURED (SINGLE-CHANNEL ONLY)` / `UNRESOLVED (MULTI-CHANNEL)`:** Absence of detected adaptation on CH24/CH12 is **not proof** that adaptation does not exist on the 3 unobserved channels or during live 4-channel link loss. |
| Stated flatly that "no additional bench experiment is required" | **Refined:** No further RF/timing bench test is needed to *select V13 as the most faithful candidate*; however, **flashing and running the actual production `F35_V13_*.bin` binary** is still required before upstream integration (current `V13_BENCH_OBSERVATIONS.csv` is an unfilled template), and **blackout equivalence** remains unmeasured under V13 without Claude's 6-minute HOPDIAG 3.4.1 test. |

---

## 1. Verification of Timing Reference Points

### 1.1 Exact Six-Stage Timing Chain in MultiProtocol V11/V13

Verified directly from `Multiprotocol.ino` (line 757–761), `SGF22_nrf24l01_V13_production_6a9cb5a7.ino`, and `SGF22_nrf24l01_f35cal4_r6_e94493f.ino`:

1. **Scheduler callback entry (`T_cb`) [`MEASURED` / `DERIVED`]:** `Multiprotocol.ino` updates `OCR1A += remote_callback() << 1`. Because `SGF22_F35_DATA_PERIOD = 3970`, successive callback entries are anchored to the hardware timer compare register at exact 3,970 µs nominal intervals (subject only to ~1–2 µs ISR/loop entry lateness measured in `792be49b`).
2. **RF channel-register write (`XN297_RFChannel()`) [`MEASURED`]:** Executed **only on `pkt1`** (`if(!(packet_count & 1))`), before payload upload. Adds +2 SPI bytes (~4–8 instructions) = **+8 µs** measured in `f35cal4 r6` D3 (independently confirmed by `C=1` redundant-write test: 187.0 µs predicted vs. 187 µs measured).
3. **Payload upload completion (`F35C_mark_trigger()`) [`MEASURED` — MCU-side]:** In `f35cal4 r6`, the reported **187 µs (`pkt1`)** and **179 µs (`pkt2`)** medians are MCU `micros()` elapsed from `T_cb` to the return of `XN297_WriteEnhancedPayload()` (end of SPI upload / CE pulse). **This is NOT directly measured over-the-air TX start.**
4. **Actual over-the-air transmission start [`DERIVED`]:** Occurs after the transceiver's constant TX PLL settling ramp (~130 µs on nRF24L01/XN297-emulated hardware) following CE trigger. Assuming constant PLL ramp across `pkt1` and `pkt2` (supported by D3 `C=1` showing zero extra completion penalty when rewriting `RF_CH`), the +8 µs upload split yields **`DERIVED`** OTA intervals:
   - `pkt1 -> pkt2`: `3,970 + (179 - 187) = 3,962 µs` **(`DERIVED`, not directly measured OTA)**
   - `pkt2 -> next ch pkt1`: `3,970 + (187 - 179) = 3,978 µs` **(`DERIVED`, not directly measured OTA)**
5. **Actual over-the-air transmission end [`DERIVED`]:** `t_OTA_start + T_air` (~150–170 µs at 1 Mbps for a 9-byte Enhanced-ShockBurst frame; constant across `pkt1` and `pkt2`).
6. **TX-complete flag detection (`XN297_IsPacketSent()`) [`MEASURED` — MCU-side]:** 100% completion in `f35cal4 r6` occurs at **W = 509 µs (`pkt1`)** and **501 µs (`pkt2`)** after `T_cb` (8 µs split, matching stage 3). Production V11/V13 runs ~300 fewer instructions before upload, giving a **`DERIVED`** 7–9 µs earlier completion (~18–20 µs margin at W520; not measured on hardware for the production binary).

### 1.2 Origin of Stock TX1/TX2 +63 to +74 µs/tour Offset

**Classification: `UNRESOLVED`.** Stock TX1 drifts ~380 ppm over 35 h (31,815–31,827 µs) and differs from TX2 (31,834 µs) by 346 ppm. The +1,984 to +2,330 ppm offset from 31,760 µs could originate from (a) ceramic-resonator oscillator tolerance (commonly ±0.2–0.5% = ±2,000–5,000 ppm), (b) an intentional ~3,978 µs / 15,911 µs stock timer reload, or (c) uncompensated MCU software loop overhead. Over-the-air captures alone cannot separate these three causes.

---

## 2. Challenging the Receiver Synchronization Model

### 2.1 Three Distinct Timestamps (Never Conflated)

1. **`last_tx` (last transmitted packet on anchor):** Known exactly from TX log.
2. **`last_ack` (last acknowledged packet / telemetry observed by TX):** Known from TX log, but **only observes the return link**.
3. **`last_rx_ctrl` (last successfully received control packet by RX):** **Unobserved** whenever forward control succeeds while the return telemetry packet is dropped. A missing telemetry reply is **not** proof of a missed control packet. In `audit_recovery_robustness.py` Axis 6 (`p_ctrl = 0.95, p_telem = 0.50`), unacknowledged control packets inflate TX-observed `last_ack -> first_ack` latency by **+29.0 ms mean** (+31.8 ms per missed return reply) while resetting RX's true timeout on `last_rx_ctrl`.

### 2.2 Reevaluation of Competing Receiver Mechanisms

- **Fixed timeout (`T_loss`) + sequential channel scan (`T_dwell`):** Best-fitting model (`INFERRED` from E2a Holm p = 0.0005, 30 valid E1/E2 trials, and 3.14 ms held-out MAE on 415 retain-one trials).
- **Pure free-running internal clock:** Inconsistent with retain-one comb lock to `last_anc_tx` and deterministic step-1 recovery at 32 ms across 6/6 E2 trials (`INFERRED` refuted as a *pure* unreset clock).
- **Hybrid mechanism** (e.g., coarse free-running scan tick reset or nudged on RX acceptance, or quantized to an internal MCU tick): **Cannot be fully excluded** by 3.97 ms slot-quantized observations (`UNRESOLVED` at sub-slot / ~1–4 ms resolution).
- **Sequence / PID influence:** E2b (n = 18 matched trials at 32/64/95 ms, T = 0.33 steps, Holm p = 1.0) only rules out *large* effects (>=1 full step). Treating p = 1.0 as proof of zero sequence/PID influence is invalid; a small or state-conditional effect remains **`UNRESOLVED`**, though unnecessary to explain existing data.
- **Control acceptance without telemetry:** Because servo outputs were never logged, whether RX resets `T_loss` on control packets whose telemetry replies are withheld (~19% at rest) is **`INFERRED`** (consistent with steady-state anchor stability) rather than directly `MEASURED`.

---

## 3. Challenging the Predicted Factory Recovery Disadvantage

### 3.1 Measured vs. Simulated Separation

- **`MEASURED`:** Retain-one bench recovery on 4 direct V11-vs-V13 identities in HOPDIAG 3.3/3.4 (pooled step-balanced V13 − V11 = +24.8 ms with the single 929 ms outlier, +15.4 ms without it; exact sign-flip p = 0.125; exact Student-t 95% CI [-3.4, +34.2] ms without outlier), plus 313 uncontrolled natural migrations showing the same matched-position lag.
- **`SIMULATED`:** Anchor-only loss (3 channels open), full-blackout recovery under V13, random/bursty loss, heterogeneous channel quality, and real-world interference. **None of these have been directly measured under V13 on hardware.**

### 3.2 Robustness & Sensitivity Ranges (`scripts/audit_recovery_robustness.py`, `[SIMULATED]`)

| Stress-Test Axis | V13 − V11 Mean (ms) | Median / IQR (ms) | P10..P90 Range (ms) | Robust? |
|---|---:|---:|---:|---|
| **1. RX oscillator ±1% / ±2% / ±5%** (around 42/41 ms) | +12.2 / +12.5 / +13.3 | +15.9 / [15.9, 15.9] | [-11.9, +15.9] | **Yes** within 42/41 ms neighborhood (V13 slower on 87–88% of draws) |
| **2. Independent 2D `(T_loss, T_dwell)` over [34..48 ms]** (64 pairs) | **+3.93** (anchor) / **+1.49** (retain-1) | +11.6 / [-10.0, +13.8] | [-13.5, +13.8] | **NO — sign-flips!** V13 is **faster** on **37.5%** of anchor pairs (`T_loss <= 39.7 ms`) and **29.7%** of retain-1 pairs (`T_dwell <= 38 ms`) |
| **3. RX timer/phase jitter (`sigma = 0 -> 8 ms`)** | +12.3 -> +9.5 (2 ms) -> +6.3 (4 ms) -> **+2.5 (8 ms)** | Shrinks toward 0 | Widens to [-15.9, +35.7] | **Attenuates sharply** under multi-millisecond timer jitter |
| **4. Markov bursty loss (mean burst 2..32 slots)** | +10.6 to +14.9 | +15.9 | [-11.9, +35.7] | **Yes** (persists at 42/41 ms) |
| **5. Heterogeneous channel quality (1 weak ch p=0.30)** | **+8.6** (step 1 weak) to **+12.9** (step 3 weak) | +15.9 | [-11.9, +15.9] | **Modulated** (~30% smaller if step 1 is weak) |
| **6. Control accepted without telemetry (`p_ctrl=0.95, p_telem=0.50`)** | +12.4 (true from `last_rx_ctrl`) | +15.9 | TX `last_ack` bias: **+29.0 ms** mean | True effect unchanged; TX-observed latency heavily biased if `last_ack` is conflated with `last_rx_ctrl` |

**Key takeaway:** The V13 channel-selective disadvantage is real *conditional on this specific receiver's `T_loss ≈ 40–44 ms, T_dwell ≈ 40–42 ms`*, NOT a universal law across all receiver timings or jitter regimes.

---

## 4. Reevaluating Whether Stock Behavior Is Fully Reconstructed

Single-frequency XN297Dump captures (TX1 on CH24/CH28; TX2 on CH12/CH9) leave **five concrete blind spots (`UNRESOLVED`)**:
1. **Dynamic changes on the 3 unobserved frequencies:** Fixed-channel `t7 ≈ 27.86 ms` proves CH24/CH12 recurs every 8 slots, but cannot see whether the TX reorders or tweaks the other 3 channels during silence.
2. **Receiver-dependent dwell changes on other frequencies:** A dwell change occurring only on an unobserved channel after a missed ACK would leave CH24 `intra` untouched (though it would alter `t7` if total tour length changed—none was seen).
3. **Transient retransmissions / out-of-band packets:** A brief retransmission on a non-monitored channel within the 7-slot gap (if compensated within the same tour) or an out-of-band packet during bind/link-loss would be invisible.
4. **Simultaneous 4-channel behavior during actual live link loss:** No multi-channel capture exists of a stock TX bound to the aircraft while the aircraft loses RF link and reacquires.
5. **Telemetry reception vs. control acceptance:** Stock captures cannot observe aircraft servo outputs; they only show TX packets and sporadic sniffer-caught `P(0)`/`P(1)` replies.

Accordingly, `d0f77d0`'s finding is narrowed to: **no adaptation was detected on the monitored channel across 129,889 flight packets (`MEASURED`); multi-channel stock adaptation during live link loss remains `UNRESOLVED`.**

---

## 5. Do the Remaining Timing Differences Matter?

### 5.1 Evaluating Stock Tour (31,823–31,834 µs) vs. Current MPM Tour (31,760 µs)

| Axis | Plausible Engineering Benefit of Changing 31,760 -> 31,824 µs? | Evidence Tag |
|---|---|---|
| **1. Protocol fidelity** | **Marginal / cosmetic (+0.2% clock match):** already inside typical ceramic-resonator tolerance; stock TX1 and TX2 themselves differ by 11 µs/tour. | `MEASURED` |
| **2. Steady-state reception** | **None demonstrated:** HOPDIAG 3.4.1 Experiment D found no detectable difference between stock-like (3968/3988) and uniform (3970). | `MEASURED` |
| **3. Recovery latency** | **None:** Simulated difference across 40–44 ms receiver grid is **±0.2–0.6 ms** (79/81 cliff-sweep points <1 ms). | `SIMULATED` |
| **4. Worst-case recovery** | **None:** P95 and worst-case latencies match within <1 ms across all regimes. | `SIMULATED` |
| **5. Control responsiveness** | **Slightly worse by 0.064 ms/tour (~0.2% slower update rate)**—physically imperceptible. | `DERIVED` |

### 5.2 Justification for Changing Any Firmware Constants

**There is NO sufficient evidence to justify changing `W520`, `P95`, `D600`, `R700`, the nominal `3,970 µs` packet period, or V13's hop traversal algorithm.** All four timing constants were retained in `792be49b` (0 misses in 134,000 W520 slots; ~18–20 µs derived production margin), and V13's traversal matches both captured stock transmitters and the receiver's 3-byte identity arithmetic.

---

## 6. Reconciliation of Proposed Bench Experiments

Reviewing every proposed experiment across Claude's revised package (`research/F35_V11_V13_RECOVERY_REANALYSIS_20261217/OPTIONAL_CONFIRMATION_EXPERIMENT.md`, `V13_BENCH_OBSERVATIONS.csv`, `FINDINGS.md`) and our earlier R2 plan (`MINIMAL_BENCH_CONFIRMATION_R2.md`):

| Proposed Experiment | Source | Classification | Rationale |
|---|---|---|---|
| **1. Production `F35_V13_*.bin` bench functional smoke test** (bind, 5-row check, radio-off / battery-off reconnect, throws/modes/trims — `V13_BENCH_OBSERVATIONS.csv`) | Claude / Bench PC template (currently **unfilled**) | **Necessary for implementation correctness** | Production `F35_V13_*.bin` has **zero logged bench runs** (only `f35cal4` and HOPDIAG exercised V13 logic). Flashing and verifying the exact release binary on hardware (motors disconnected) is mandatory before upstream integration. |
| **2. 6-minute HOPDIAG 3.4.1 blackout test on `08 00 92` (ASC vs. TABLE, 32 trials/arm)** | Claude (`OPTIONAL_CONFIRMATION_EXPERIMENT.md`) | **Valuable for independent model validation** & **Necessary for RF performance claims** (specifically blackout equivalence) | E2 tested blackouts only under TABLE; this 6-minute test directly validates the model's blackout prediction under V13 and provides a ±10 ms equivalence test if RF-equivalence claims are desired. **Not** required to select V13. |
| **3. 12-minute HOPDIAG 3.4.1 retain-one randomized-phase screening** | Prior audit (`MINIMAL_BENCH_CONFIRMATION_R2.md`) | **Redundant given existing evidence** | Retain-one comb mechanics are already resolved to 0.0 ms median precision across 415 trials and 313 natural migrations; re-testing retain-one adds little beyond what blackout testing checks. |
| **4. Servo-output / control-acceptance per-channel test** | Mentioned in `FINDINGS.md` & `EVIDENCE_MATRIX_20261217_v341.md` | **Necessary for RF performance claims** (control-plane equivalence) | Telemetry replies do not directly prove servo control acceptance; however, a basic manual stick/surface check during Experiment #1 covers functional correctness without needing a full automated servo-tag rig. |
| **5. Further stock-like (3968/3988) vs. uniform (3970) timing sweeps** | Prior Exp D follow-up | **Unlikely to resolve any outstanding question** | Effect size is ±0.2–0.6 ms simulated; statistically indistinguishable from noise at any practical sample size. |

**Reconsidering our earlier statement ("no additional bench experiment is required"):**
- **For selecting V13 as the candidate firmware over V11:** No additional RF-benchmarking experiment is required.
- **For upstream integration / claiming functional verification of the release binary:** **One minimal bench verification IS required**—flashing the actual production `F35_V13_AETR.bin` binary and completing the ~5–10 minute functional checklist in `V13_BENCH_OBSERVATIONS.csv` (motors disconnected).
- **For claiming broadband blackout RF equivalence:** Claude's **6-minute HOPDIAG 3.4.1 blackout test** (`OPTIONAL_CONFIRMATION_EXPERIMENT.md`) is the single smallest justified experiment (no firmware build, 1 bind, 64 trials).

---

## 7. Definitive Engineering Recommendation

1. **Is V13 currently the most faithful known implementation of the stock protocol?**
   **Yes.** V13 is the only build that reproduces the 3-byte wrapped hop-row rule (`(id0+id1+id2) % 5`) and the mod-4 traversal selector (`(id0+id1+id2) & 3`) matching both captured stock transmitters (TX1 `08 00 92`, TX2 `08 00 B1`) and all tested receiver identities.
2. **Is there evidence of an implementation-induced timing defect in V13?**
   **No.** V13's ISR/SEND path is byte-identical to V11, executes ~300 fewer instructions than `f35cal4 r6` (derived ~18–20 µs margin at W520), and matches the stock dwell structure within ~0.2% tour period.
3. **Could the predicted slower recovery be an inherent characteristic of the factory traversal rather than a defect in our implementation?**
   **Yes.** Under this receiver's measured timeout/scan constants (`T_loss ≈ 40–44 ms, T_dwell ≈ 40–42 ms > T_tour ≈ 31.8 ms`), any co-rotating factory-order transmitter—including stock TX1 and TX2 in our counterfactual replay—incurs the same ~8–13 ms channel-selective comb lag relative to non-factory permutations, while gaining a lower worst-case blackout latency (35.7 vs. 51.6 ms).
4. **Is there any defensible reason to retain an intentionally different traversal in production?**
   **No.** Intentionally breaking protocol fidelity to chase a parameter-sensitive ~8–13 ms (~0.4 tour) bench retain-one advantage on one receiver's specific 41–42 ms oscillator—while *worsening* worst-case blackout latency (51.6 vs. 35.7 ms) and risking incompatibility with any F-35 receiver revision that has shorter `T_loss <= 39.7 ms` (where factory order is actually *faster*)—is poor engineering.
5. **Is there sufficient evidence to recommend changing any timing constants?**
   **No.** Keep `W520`, `P95`, `D600`, `R700`, `SGF22_F35_DATA_PERIOD = 3970`, and `SGF22_F35_BIND_PERIOD = 15910` unchanged.
6. **What remains necessary before recommending V13 for upstream integration?**
   1. Flash the exact production `F35_V13_AETR.bin` binary and execute a logged functional bench verification (bind, 5-row check, surface throws/modes/trims, radio-off & battery-off reconnect, motors disconnected) to replace the unfilled `V13_BENCH_OBSERVATIONS.csv` template.
   2. Optionally (only if claiming measured blackout equivalence): run Claude's 6-minute HOPDIAG 3.4.1 blackout confirmation on `08 00 92`.
   3. Update V13 release notes to remove the contradicted claim that matching traversal speeds up single-channel recovery (state accurately that it reproduces OEM traversal, is steady-state equivalent, and bounds blackout worst-case latency).
7. **What claims can we responsibly communicate to Pascal?**
   - **Can state as `MEASURED`:** (a) Receiver hop-row selection follows 8-bit wrapped `(id0+id1+id2) % 5` across all tested identities (including explaining the Dec 9 `08 01 92` failure); (b) receiver recovery scan order follows `(id0+id1+id2) & 3` and matches both captured stock transmitters (TX1 `08 00 92`, TX2 `08 00 B1`); (c) `W520/P95/D600/R700` achieved 0/134,000 misses across Dec 14/17 calibration runs and the 8 µs pkt1/pkt2 split is the `RF_CH` SPI write; (d) steady-state reception shows no order penalty; (e) stock TX1/TX2 tour is 31,823–31,834 µs (+63–74 µs vs. MPM 31,760 µs) with 15,911 µs exact half-tour bind period.
   - **Must qualify honestly (do NOT overclaim):** (a) Do not claim V13 improves single-channel recovery (bench retain-one was slower by ~15–25 ms due to `T_dwell > T_tour` comb alignment, which counterfactual modeling shows is intrinsic to the factory traversal rather than a V13 timing bug); (b) do not claim production `F35_V13_*.bin` has been bench-logged until the smoke test is run; (c) do not claim formal RF/blackout equivalence or outdoor flight validation without those measurements.
