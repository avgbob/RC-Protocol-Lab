# Minimum Decisive Confirmation Experiment (V11 vs. V13)

## 1. Purpose & Justification
Existing data neither demonstrate that V13 improves the RF link nor establish equivalence between V11 and V13 (**0/29** comparisons pass TOST equivalence within `+/-3.0 pp` or `+/-16.0 ms`), and three key gaps remain:
1. No powered, interleaved W520 comparison of V11 vs. V13 across non-trivial selectors (especially **selector 3 `REV` / `1423`**, which has never been transmitted on air).
2. No randomized-phase interruption test comparing V11 vs. V13 (to test whether the exploratory `(RX_step, TX_pos)` phase-beating penalty disappears under random fade phase).
3. No production `F35_V13_AETR.bin` bench smoke verification.

This protocol is the **smallest decisive bench experiment** capable of resolving steady-state equivalence and interruption recovery using **existing USB-controlled firmware** (`f35cal 4` / `HOPDIAG 3.4.1`) with **zero firmware modifications** and **no large experimental matrix**.

---

## 2. Experimental Design (Single ~35-Minute Bench Session)

### Fixed Controls (Held Strictly Constant)
- **Hardware:** Same IRX4 Plus module, Q X7 radio, SAYZON F35 aircraft (EDF motor physically disconnected), fixed desk geometry marked with tape, operator stepped ≥2 m away during all measurement blocks.
- **Timing & Payloads:** Production constants `W = 520, P = 95, D = 600, R = 700, T = 3970 us`, identical neutral control payloads (no stick motion during steady-state blocks).
- **No Rebinding Between Arms:** Switch between V11 (`TABLE`, `O=1`) and V13 (`sum & 3`, `O=0`) **live via USB command** on the exact same bound identity and frequency row.

### Part A — Interleaved Steady-State Equivalence Test (`f35cal 4 r6`, ~15 minutes)
- **Identities (3 total, all on strong RF rows 0 or 4 to avoid weak-channel confounding):**
  1. **Negative control (`sum & 3 = 0`):** e.g., `2F 00 3D` (row 3) or a row-4 `sum & 3 = 0` ID (`08 00 94`? No, row 4 `sum % 5 = 4, sum & 3 = 0` → `sum = 144 = 0x90`, e.g. `08 00 88` → `0x90 % 5 = 4, 0x90 & 3 = 0`). Here V11 and V13 transmit the **exact same order** (`TABLE`), directly measuring instrumentation + environmental drift.
  2. **Non-trivial Test 1 (`sum & 3 = 1`, `DESC` vs `TABLE`):** `08 00 B1` (stock TX2, row 0).
  3. **Non-trivial Test 2 (`sum & 3 = 2`, `ASC` vs `TABLE`):** `08 00 92` (stock TX1, row 4).
  *(Optional 4th identity if selector-3 live switching is already supported in `f35cal 4`: `08 00 97`, row 4, `sum & 3 = 3`, `REV` vs `TABLE`.)*
- **Block Structure:** Per identity, **12 randomized, interleaved paired blocks** (`AB` or `BA` randomly per pair via seeded PRNG), **2,000 slots per block** (~7.94 s per block; ~3.2 min per identity; 48,000 slots per identity).
- **Power / Sample Size Rationale:** In `D1-order-jump`, the paired-block SD of `V13 - V11` anchor-normalized reply rate was ~`3.2 pp`. With `n = 12` paired blocks per identity, the expected 90% TOST CI half-width is `t_{0.95, 11} * 3.2 / sqrt(12) ≈ 1.66 pp`, giving **>85% power** to establish TOST equivalence within **`+/-3.0 pp`** if the true difference is `<= 1.0 pp`.

### Part B — Randomized-Phase Controlled Short Interruptions (`HOPDIAG 3.4.1`, ~15 minutes)
- **Identities (2 total):** `08 00 92` (row 4, V13 = `ASC` vs V11 = `TABLE`) and `08 00 B1` (row 0, V13 = `DESC` vs V11 = `TABLE`).
- **Interruption Type:** Valid advancing blackouts (all 4 channels silent for **48 ms** and **95 ms**, i.e., 1.5 and 3.0 tours — matching `E2` valid gaps with 0 TX timeouts) with **randomized start phase** across the 8 tour slots (`0..7`).
- **Block Structure:** **12 interleaved pairs per identity** (6 at 48 ms, 6 at 95 ms), alternating V13 vs V11 without rebinding.

### Part C — Production `F35_V13_AETR.bin` Sanity Check (~5 minutes)
- Flash production `F35_V13_AETR.bin` (`a49be5fc`), bind to `08 00 92` and `08 00 B1`, confirm throttle activation, servo response, and telemetry lock (qualitative functional check; motors disconnected).

---

## 3. Prospectively Declared Confirmation Rules (Fixed Before Data Collection)

1. **Primary Endpoint (Part A):** Paired-block difference `Delta_anc = anchor_reply_rate(V13) - anchor_reply_rate(V11)` in percentage points, evaluated at the **paired-block level** (`n = 12` pairs per identity).
2. **Primary Statistical Test (Part A):** Two One-Sided Tests (TOST) at `alpha = 0.05` (90% paired CI) against equivalence margin **`[-3.0 pp, +3.0 pp]`**:
   - **Equivalence confirmed** iff 90% CI lies strictly inside `[-3.0, +3.0] pp` AND negative control (`sum & 3 = 0`) also lies inside `[-3.0, +3.0] pp`.
   - **Superiority / Inferiority detected** iff 95% CI excludes `0` and survives Holm-Bonferroni correction across tested identities.
3. **Secondary Endpoint (Part B):** Paired difference in post-blackout first-reply latency `Delta_rec = recovery_ms(V13) - recovery_ms(V11)` against TOST margin **`[-16.0 ms, +16.0 ms]`** (half a 31.76 ms hop tour).
4. **Pre-Declared Exclusion Rules (Zero Ad-Hoc Drops):**
   - Exclude any block with `timeouts > 0`, `hbto > 0`, `disc > 0`, or operator-logged physical disturbance *before* unblinding arm labels.
   - Do **not** exclude anchor migrations or low-reply blocks unless caused by a logged hardware fault; report sensitivity with and without migration blocks.
5. **Scope Guardrail:** Even if Part A and Part B confirm telemetry equivalence, they still measure **RX→TX telemetry only**—do not extrapolate to outdoor flight range or per-channel control acceptance without direct control-channel instrumentation.
