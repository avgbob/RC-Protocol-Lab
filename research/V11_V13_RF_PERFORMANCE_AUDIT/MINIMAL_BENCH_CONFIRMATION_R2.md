# Minimal Bench Confirmation Plan — Revision 2 (10–15 Minute Screening Protocol)

- **Supersedes (for screening):** `MINIMUM_CONFIRMATION_EXPERIMENT.md` (~35-minute R1 plan, preserved untouched)
- **Firmware verified against source:** `HOPDIAG 3.4.1` (`F35_hopdiag_core.h`) and `f35cal 4 r6` (`F35_cal4_r6_e94493f.h`)
- **Safety prerequisite:** **Motors physically disconnected** (`MOTORS_DISCONNECTED CONFIRMED`); fixed physical aircraft/TX geometry, fixed payload, fixed W520 timing.

---

## 1. What Was Already Resolved Without Extra Hardware Testing

Before spending any bench time, the phase-bias reconstruction and counterfactual model resolved four questions from the original 35-minute R1 plan:
1. **Steady-state parity at W520:** Already confirmed by `D1-order-jump` (`-1.05 pp`, `p = 0.750`) and firmware diff (byte-identical `F35_callback` / `F35_send_control`). No further steady-state calibration is required unless testing production `F35_V13_*.bin` directly.
2. **Mechanism of the HOPDIAG retain-one gap:** Already explained to `3.14 ms` out-of-sample MAE by the `T_loss ≈ 42 ms, T_dwell ≈ 41 ms` vs. `T_tour = 31.76 ms` beat-frequency comb.
3. **Whether `cut_phase = 0` alone caused the gap:** Modeled directly (`+7.49 ms -> +6.91 ms` `[Simulated]` under uniform phase `0..7`).
4. **Full-blackout parity prediction:** Model predicts **`-0.34 ms`** `[Simulated]` (no V13 penalty under full RF blackouts).

**What still requires hardware measurement (only if the operator wants empirical confirmation):**
1. **Empirically confirm the model's two falsifiable predictions** on a known factory-order identity (`08 00 B1` or `08 00 92`):
   - **(H1 — Full blackout parity):** Under interleaved valid frozen blackouts (`cutlen=0, gapms>0`), `|V13 - V11| < 12 ms`.
   - **(H2 — Phase-balanced retain-one):** Under interleaved retain-one with balanced `sr_phase ∈ {0..7}` and matched `TMAP`, V13's step-balanced median recovery remains `~+8 to +16 ms` slower than V11 (confirming the beat-frequency mechanism rather than session drift).
2. **True `TABLE`-vs-`TABLE` null control** interleaved in the exact same run to directly measure within-run repeatability.
3. *(Optional, 2 min)* **Selector 3 (`REV`, `SET order 4`)** first-ever on-air verification if bound to `08 00 97` or `08 05 92`.

---

## 2. Firmware Command Verification & Unavoidable Limitations

Every command below was verified directly in `HOPDIAG 3.4.1` (`F35_hopdiag_core.h`):

| Command | Source Verification (`F35_hopdiag_core.h`) | Supported? | Notes / Unavoidable Limitations |
|---|---|---:|---|
| `IDENT3 <id0> <id1> <id2>` | `C_IDENT3` — sets 3-byte ID | **Yes** | Use currently bound ID (`08 00 B1` or `08 00 92`) to avoid rebinding |
| `SET order <0..5>` | `C_ORDER`: `ORD[6][4]` (`0=ASC`, `2=TABLE`, `4=REV`, `5=DESC`) | **Yes** | **Limitation:** Rejected while `busy` (`if(busy || arg > 5) ok = 0`). Interleave by running short `rounds=1` sessions back-to-back **without rebinding** |
| `SR <cutlen> <phase> <probe> <gapms>` | `C_SR`: `cutlen 0|8..2000`, `phase 0..63`, `probe 0..64`, `gapms 0..5000` | **Yes** | **Limitation:** Only one fixed `phase` per session; host script rotates `phase = 0,1,2,3,4,5,6,7` across back-to-back short sessions! |
| `TMAP <k0> <k1> <k2> <k3>` | `C_TMAP`: `0..3` kept rank, `8` none, `9` no cut | **Yes** | Ensures matched post-cut transition sets across V11 and V13 |
| `SET mode 9`, `SET comp 1`, `SET timing 0` | `C_MODE`, `C_COMP`, `C_TIMING` | **Yes** | Retain-one / blackout mode at W520 |
| `MOTORS_DISCONNECTED CONFIRMED`, `ACT YES`, `START` | Safety interlock & run start | **Yes** | Required before `START` |
| `f35cal 4 r6` live `S ... O=0|1` | `F35_cal4_r6_e94493f.h` L604 | **Yes** | **Limitation:** Steady-state only (no retain-one cuts or blackouts); switches order live on `(packet_count & 7) == 0` |

---

## 3. Sample Size Calculation From Observed Variance

- Observed paired within-identity step-balanced recovery SD across interleaved / clean trials (excluding the single 929 ms outlier): **`σ_diff ≈ 12–15 ms`** per round of 4 transitions.
- For a **10–15 minute exploratory screening campaign** (explicitly separated from confirmatory hypothesis testing):
  - **`N = 8` interleaved phase-balanced pairs** (`phase = 0..7`, 1 pair per phase, `V13` vs. `V11`) gives `SE ≈ 14 / √8 ≈ 5.0 ms` (95% half-width `±11.8 ms`, `df = 7`), sufficient to screen whether the retain-one gap is near the modeled `+7 to +16 ms` vs. zero, and whether full blackouts are within `±12 ms`.
- For **prospectively declared confirmation** (`80%` power, two-sided `α = 0.05`, `±10 ms` equivalence / `12 ms` MDE at `σ = 14 ms`):
  - Requires **`N = 16` independent interleaved pairs** (`n = 2 × (1.96 + 0.84)^2 × (14/12)^2 ≈ 21` for two-sample or `≈ 13–16` paired rounds) across at least **2** identities (`08 00 B1` and `08 00 92`).
- **Stopping rule:** Do **not** extend a screening run to chase `p < 0.05`. Declare screening vs. confirmation prospectively before sending `START`.

---

## 4. Shortest Useful Screening Protocol (~12 Minutes Total, Single Bound ID)

Use whichever known factory-order identity is **currently bound** (`08 00 B1` [`DESC` = `order 5`] or `08 00 92` [`ASC` = `order 0`]) so **zero rebinding** occurs. Host script executes three back-to-back blocks on `HOPDIAG 3.4.1` (no physical contact with aircraft between blocks):

1. **Block A — Interleaved Phase-Balanced Retain-One (~6 min, 16 short `rounds=1` sessions):**
   - For `phase` in `0, 1, 2, 3, 4, 5, 6, 7` (alternating `V13 -> V11` on even phases, `V11 -> V13` on odd phases):
     - `SET order <5 or 0>` (V13) vs. `SET order 2` (V11)
     - `SR 120 <phase> 0 0` (120-slot = 476 ms retain-one cut at exact `sr_phase`)
     - `TMAP 0 1 2 3`, `SET rounds 1`, `START`
2. **Block B — Interleaved Full Frozen Blackouts (~3 min, 12 short sessions):**
   - Alternating `V13` and `V11` across `gapms ∈ {80, 120, 160, 200, 250, 300}` ms (6 pairs):
     - `SR 0 0 0 <gapms>` (`cutlen = 0` triggers valid frozen blackout in HOPDIAG 3.4.1!)
     - `SET rounds 1`, `START`
3. **Block C — True `TABLE`-vs-`TABLE` Negative Control (~3 min, 8 short sessions):**
   - Run `SET order 2` (`TABLE`) vs. `SET order 2` (`TABLE`) across `phase ∈ {0, 2, 4, 6}` (4 identical pairs) using the exact same `SR 120 <phase> 0 0` command to measure empirical within-session null drift directly.

**Total bench time:** **~12 minutes** (0 rebinds, 0 firmware edits, motors disconnected). If the operator does **not** need empirical confirmation of the `-0.34 ms` blackout parity prediction, **even this 12-minute screening run is optional** — the existing data + out-of-sample validated model already explain the `~12–16 ms` retain-one phase-beating effect and show no flight-safety blocker.
