# Executive Summary — SGF22 Protocol Family Unified Architecture Investigation

**Branch:** `research/sgf22-unified-family-architecture`  
**Frozen Predictions Commit:** `b4797176c4c78320aad63ce9ea9ad7b1698b9805` (`P51_A160_FROZEN_PREDICTIONS.md`, SHA-256 `3af78d59ef52b0a8872e7c1abfe941312d5c5813025cee38ab75579192cbd262`, committed **before** inspecting `#1195`, which still has photos only and zero RF/SPI captures as of 2026-12-18).

---

## Core Takeaway

The SGF22-family aircraft represent **multiple generations of one shared OEM protocol lineage** (Gen-1 Legacy: SG F22, F22S, J20, T28, FX922; Gen-1.5 divergent branch: SGF22-CX10; Gen-2 Enhanced: SAYZON F35) — **NOT** one monolithic firmware binary with a single config byte, and **NOT** merely unrelated protocols sharing an XN297 RF chip. We can reuse the recovered **core mathematical rules** (bind address, 5×4 hop table, `sum8 % 5`, `sum8 & 3` mod-4 traversal, TREA sticks, CRC-8 flight addressing) as a diagnostic and implementation toolkit, while keeping **separate compact Gen-1 and Gen-2 transport engines** because a fully parameterized profile engine actually **increases** flash usage (`+5.8%` ROM, `2×` RAM) on flash-constrained targets like T18 and T-Lite AIR.

---

## Final Engineering Verdict — Direct Answers to All 10 Questions (Section 15)

1. **Are we dealing with one underlying protocol family?**  
   **Yes — as a multi-generation OEM protocol family** `[MEASURED + INFERRED]`. Six verified products share the exact 40-bit bind address `C7 95 3C BB A5`, TREA 8-bit stick layout, `42 10`/`10 42` trailer, and `sum8 & 3` mod-4 traversal, organized into three tiers: Gen-1 core (F22, F22S, J20, T28), Gen-1.5 branch (SGF22-CX10), and Gen-2 evolution (SAYZON F35). Brand/chipset lookalikes (ParkTen J3 Cub = `XK2`, CX-10 Green/Blue = `CX10`, `#801` J20 = `FX9630`, WPL, V761) are genuinely unrelated.

2. **Which rules have genuinely been recovered?**  
   - **`[MEASURED]` Recovered invariants:** Bind address `C7 95 3C BB A5` (1M scrambled CRC-en); canonical 5×4 frequency table `[12..71]` indexed by `sum8 % 5` (excluding SGF22-CX10); `sum8 & 3` mod-4 traversal (`0=1324, 1=1432, 2=1234, 3=1423`, `p = 3.57 × 10^-6` across 7 non-derivation tests); TREA 8-bit stick order; Gen-1 bit-6 (`+0x40`) bind flag & `AA 55`/`42 10` trailers; Gen-2 F35 `55 id0 id1 id2 CRC8_0x07` flight address, `A0/A1` ACK bind, 9B `10 42` payload, and 40–42 ms RX timeout/scan model.
   - **`[DERIVED]` New mathematical proof:** Band 3 (`57, 61, 65, 68, 71`, diffs `+4, +4, +3, +3`) is **non-Sturmian** — zero single real-valued affine floor formulas `base + floor(a*r + b)` can generate it, confirming the table is a 20-byte ROM LUT or piecewise rule.

3. **Which seemingly unrelated implementations share those rules?**  
   - **Cheerson CX-10 Red (`SGF22_CX10`, `#542`)** shares the `C7 95 3C BB A5` address, 12B `42 10` frame, TREA sticks, and `sum8 & 3` mod-4 traversal (`4C D7 -> 1423` after XN297Dump Bug-1 correction) despite using a different `[55..75]` frequency band, non-Enhanced PHY, and `4,160 µs` dwell `[MEASURED]`.
   - **No out-of-family MultiProtocol implementation** (CX10 Green/Blue, XK, XK2, FX, WPL, V761, KF606, YD717) shares these rules `[MEASURED]`.

4. **Can one compact implementation support all verified variants?**  
   **Yes** — our isolated C11 implementations (`Arch A`, `Arch B`, `Arch C`) all pass **12/12 subprotocol × bind byte-equivalence tests** `[MEASURED]`. However, **Arch B (shared init/math/stick/telemetry helpers + separate Gen-1 and Gen-2 transport callbacks)** is strictly superior to a single monolithic profile-driven callback (**Arch C**).

5. **Would a shared implementation reduce flash consumption?**  
   - **Arch B (shared helpers + 2 transport engines): YES, modestly** — `-69 B (-2.7%)` ROM and `-1 B` RAM at `-Os` (`-102 B / -3.2%` at `-O2`) vs. existing V13 (Arch A), with zero added ISR branching `[MEASURED on GCC 14.2.0 x86_64]`.
   - **Arch C (fully parameterized profile engine): NO — it INCREASES flash** by `+148 B (+5.8%)` ROM and `2×` RAM (`+203 B / +6.3%` at `-O2`) due to the 185 B `.rodata` profile table and runtime dispatch overhead `[MEASURED]`. **Keep Arch A for PR #1231; only adopt Arch B if/when a 2nd Gen-2 aircraft is verified.**

6. **Which remaining uncertainties can be resolved from existing data?**  
   Virtually none of the major remaining uncertainties can be resolved from existing data alone — we have already exhausted the 129,889 F35 stock packets, all 6 in-family upstream captures, the Dec 17 calibration/confirmation logs, and the mathematical structure of the 5×4 table. Only minor code/log audits (e.g., cross-checking `SGF22_CX10` `4,160 µs` dwell vs MPM `1,550 µs`) were newly extracted from existing captures here.

7. **Which remaining uncertainties require new captures or receiver experiments?**  
   - `#1195` V214 P-51D & A160 family membership (needs 1 stock TX capture).
   - Non-F35 `sel = 1/2` stock traversal verification (needs 1 F22S `29 B4` or CX-10 `50 E1` raw AUTO log).
   - F35 `T0 <= 39.7 ms` vs `>= 40 ms` single-channel anchor-only loss sign (needs Generalized HOPDIAG `MASK 0111` test).
   - F35 `08 00 91` anomaly, CH6 AUX/trim bench check, and actual flight validation.

8. **What is the minimum evidence needed to support the P-51D and A160?**  
   (1) One raw XN297Dump AUTO or SPI bind+flight capture from the stock V214 TX (immediately scores 13 of 16 frozen predictions in `P51_A160_FROZEN_PREDICTIONS.md`), (2) one stick+switch sweep capture (scores TREA + mode flags), and (3) one motor-disconnected bench control-surface test (never treating bind ACK or telemetry as proof of control acceptance).

9. **Could this investigation materially simplify future MultiProtocol reverse engineering?**  
   **Yes.** Combining (a) the recovered SGF22 Gen-1/Gen-2 checklist & math rules, (b) the 2-line fix to `XN297Dump` AUTO's Phase-3 bugs, and (c) the **Generalized HOPDIAG plan** (`PROF/ADDR/TPL/MASK` host verbs, zero firmware rebuilds) turns future SGF22-family aircraft decoding from multi-day firmware iteration into a ~20-minute programmable bench session.

10. **What are the three highest-value discoveries still realistically obtainable?**  
    1. **Raw stock capture of `#1195` SAYZON V214 P-51D / A160** (prospective blind test of whether Gen-2 SGF22 is a multi-aircraft SAYZON platform).
    2. **Raw stock AUTO capture of ParkTen F22S `29 B4` (or CX-10 `50 E1`)** (first non-F35 raw stock test of a `sel = 1` prediction).
    3. **Direct anchor-only loss measurement on F35 via Generalized HOPDIAG `MASK 0111`** (plus F35 V13 flight validation), resolving the last open RF-recovery sign ambiguity.

*(Full ranked list in `MINIMUM_FUTURE_EXPERIMENTS.md`.)*
