# V11/V13 confirmation run, 17 Dec 2026: final interpretation

**Sources:**
- This package: S1.0, Stage 1 and Stage 2 (pre-registration `db6193f`).
- Grok's stock-timing completeness review: branch `research/f35-stock-timing-completeness-20261217` at `f35ce5b6`. Its files are present; I report its claims as Grok classifies them and did not re-run its scripts.

**Evidence classes:**
- **MEASURED:** observed on hardware or in captures.
- **MODEL-DERIVED:** model parameters or outputs fitted to measured data.
- **SIMULATED:** model output under assumptions.
- **EXPLORATORY:** analysis not pre-registered.
- **UNRESOLVED:** not settled.

## 1. Results of this run

| # | Finding | Class |
|---|---|---|
| R1 | **Identities:** RX 50/51/52/53 generate 2F 00 6A/6B/6C/6D, read from HOPDIAG H records (the same generator as V13). The everyday identity, RX 50, is selector 1: V13 sends DESC, V11 the table order. The earlier assumption n0 = 2F 00 3D was wrong for this radio model | MEASURED |
| R2 | **Production V13 functional bench checks: 5/5 PASS.** Normal bind, telemetry and surfaces on DESC, ASC and REV, with no twitches or dropouts. Reconnects without a rebind after aircraft power loss (about 1 s) and radio power loss (instant). The activation throttle blip was needed after both | MEASURED, **operator observations on the bench; not flight validation** |
| R3 | **Model selection:** among four pre-specified clock models, the 40–42 ms step model is selected (log-LR ≥ 70.8 vs each). This also holds under the V13 traversal alone (≥ 51.5) and the V11 traversal alone. The 31.76 ms tour clock is rejected | Inference from MEASURED first-reply slots (pre-registered) |
| R4 | **Receiver timeout and scan dwell:** T0 is about 36–46 ms and D about 37.5–46.5 ms (approximate 95 % profile region). They are constrained jointly along T0 + D ≈ 78–84 ms | **MODEL-DERIVED** from measured hardware observations |
| R5 | **Full blackouts of 8–164 ms, selector 2:** 0 failed (censored) recoveries in 48 trials; 1 late recovery (V13 arm, 55.6 ms). Uncapped mean / max: V11 traversal 22.8 / 47.6 ms, V13 traversal 21.6 / 55.6 ms | MEASURED |
| R6 | **V13 − V11 blackout recovery:** **no statistically detectable difference.** −1.2 ms, p = 0.875; 90 % CI −9.2 to +6.8 ms; 95 % CI −11.7 to +9.3 ms. Equivalence within ±7.94 ms is not established (INCONCLUSIVE) | MEASURED |
| R7 | **Negative control:** passed its pre-registered check. N − A = −3.7 ms, p = 0.39; 95 % CI −11.7 to +5.8 ms. A single run does not establish the pipeline's false-positive rate | MEASURED |
| R8 | **Anchor imbalance:** anchor 71 in 25 of 48 trials; only 7 of 16 (gap × anchor) cells had both arms | MEASURED |
| X1 | The step model's single-channel (anchor-only) V13 penalty, evaluated over the R4 plateau: **+15.9 ms for T0 ≥ 40, −7.3 ms for T0 ≤ 39.5** (61 % of plateau points). The sign is **not determined** by this run | EXPLORATORY, MODEL-DERIVED |
| X2 | Within that plateau, the 519 earlier retain-one trials, which were the fitting data, favour T0 ≥ 40 (404 vs at most 370 first-opportunity matches). This leans toward "V13 about 16 ms slower after anchor-only loss". It is not a confirmation | EXPLORATORY |

## 2. Grok's findings and their bearing

| Grok claim | Grok's class | Bearing of this run |
|---|---|---|
| The V13 traversal matches stock TX1/TX2 and every tested receiver identity; V13 is the most faithful known implementation | MEASURED | Unchanged; R2 adds the production binary's functional bench checks |
| No implementation-induced timing defect in V13; SEND/ISR path byte-identical to V11 | MEASURED (code) | Unchanged |
| 3,962 / 3,978 µs OTA spacing is derived; the origin of the stock +63–74 µs/tour offset is unresolved | DERIVED / UNRESOLVED | Not addressed |
| The slower channel-selective recovery is inherent to the factory traversal (about 8–13 ms at T_loss ≈ 40–44, T_dwell ≈ 40–42 ms) | SIMULATED | R3/R4 place the receiver near that range but do not exclude T_loss ≤ 39.7 ms, where the effect reverses (X1). X2 leans toward the range where it applies |
| The penalty is not universally robust: it reverses for T_loss ≤ 39.7 ms and timer jitter shrinks it | SIMULATED | Independently matched by X1; this run does not remove the uncertainty |
| Worst-case blackout latency: V13 35.7 ms vs V11 51.6 ms | SIMULATED | **Remains a simulation result, not an experimentally established upper bound.** The measured maxima (55.6 ms V13 arm, 47.6 ms V11 arm; 16 trials per arm at 4 gap lengths) neither confirm nor test worst cases |
| A production V13 smoke test is necessary before upstream integration | Recommendation | Done (R2), as bench operator observations |
| The blackout test is needed only to claim measured blackout equivalence | Recommendation | Done; equivalence **not** established (R6) |
| Keep W520 / P95 / D600 / R700 / 3,970 / 15,910 µs unchanged | Recommendation | Nothing here bears on them; nothing was changed |
| Stock adaptation absent on the one monitored channel; the other channels are unresolved | MEASURED / UNRESOLVED | Not addressed |

## 3. Recommendation

1. **Factory protocol fidelity.**
   - V13 reproduces the factory hop-row and traversal rules for both captured stock transmitters and every tested receiver identity (Grok, MEASURED).
   - This run measured the module's own identities: RX 50/51/52 cover all three orders V11 never sends.
   - On fidelity grounds, **V13 is the preferred implementation.**
2. **Functional bench validation.**
   - Production `F35_V13_AETR.bin` passed 5/5 pre-registered functional checks: bind, telemetry, surfaces, three new orders, aircraft and radio power-loss reconnect.
   - These are **operator observations on the bench**. Not checked: CH6 AUX, trims, throws, the TABLE-order identities.
   - This is sufficient evidence of functional correctness on the bench, **not** of airworthiness.
3. **RF performance uncertainty.**
   - **Full blackouts (selector 2):** no failed recoveries and no statistically detectable V11/V13 difference (95 % CI −11.7 to +9.3 ms). Equivalence is not shown.
   - **Single-channel loss:** not measured, and not producible with HOPDIAG 3.4.1. The model's sign depends on T0 (X1); existing retain-one data lean toward V13 being about 16 ms slower (X2, exploratory).
   - **Grok's worst-case blackout advantage for V13** is simulated, not established.
   - **No RF-performance superiority** can be claimed for either version.
4. **Outstanding flight validation.**
   - No flight test has been run.
   - In-flight loss statistics (blackouts vs single-channel losses) are unknown. They decide how the unresolved single-channel question should be weighed.
   - Flight validation, or a direct anchor-only loss measurement (which would need new diagnostic firmware), remains outstanding before any claim about real-world recovery.

**Unchanged:** no change to timing constants, V11, V13 code, releases or PR #1231 follows from this run. Stage 3 was not run and is not authorised.

**Bench end state:**
- The module holds production V13 (`3276faf4`).
- Restore checkpoint 5 (RX 50 rebind) is **pending** operator confirmation (`CHECKPOINT_LOG.md`).
