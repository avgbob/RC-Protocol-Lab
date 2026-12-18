# Stage 2 results: blackouts by traversal, receiver-clock discriminator, negative control

- **Run:** 17 Dec 2026, 23:13:55–23:24:14 local (04:13:55–04:24:14 UTC, 18 Dec).
- **Pre-registration:** `db6193f`.
- **Firmware:** HOPDIAG 3.4.1 USB.
- **Identity:** 08 00 92 (selector 2: V13 = ASC, V11 = TABLE).
- **Rebuild:** `sh scripts/run_all.sh`, which reproduces every file in `derived/` byte for byte.

## Run integrity (measured)

- 24/24 sessions ran (status RUN), and 24/24 acquisitions were ok.
- Link: 0 checksum errors, 0 sequence gaps.
- 48/48 blackout trials were valid (reason 0, L record tx_complete = 1). Every resume deviation was within ±2 µs.
- Allocation was exactly as scheduled: 16 blackouts and 16 no-cut controls per label.

## Failed, late and censored recoveries; uncapped recovery times (measured; separate from the capped statistic)

| Label | n | Failed (censored) | Late (first reply > 12 slots) | At or beyond the 40-slot cap | Uncapped mean | Uncapped median | Uncapped max |
|---|---|---|---|---|---|---|---|
| T (V11 TABLE) | 16 | 0 | 0 | 0 | 22.8 ms | 23.8 ms | 47.6 ms |
| A (V13 ASC) | 16 | 0 | 1 | 0 | 21.6 ms | 23.8 ms | 55.6 ms |
| N (V13 ASC, negative control) | 16 | 0 | 0 | 0 | 17.9 ms | 23.8 ms | 31.8 ms |

The single late recovery was session 13 (label A, 8 ms gap, anchor 71). Its first reply came at slot 14 (55.6 ms); M40 had predicted slot 6.

**Per-condition first-reply slots** (each slot is 3.97 ms):

| Traversal | 8 ms gap | 40 ms | 96 ms | 164 ms |
|---|---|---|---|---|
| TABLE (V11) | 2, 2, 6, 6 | 2, 8, 2, 8 | 12, 8, 6, 4 | 7, 6, 6, 7 |
| ASC (V13, A + N) | 4, 4, 4, 6, 14, 6, 6, 6 | 8, 2, 2, 4, 0, 2, 4, 6 | 6, 2, 0, 6, 4, 0, 8, 6 | 6, 6, 7, 6, 6, 6, 6, 6 |

## P1a. Model selection among four candidate clocks (inference from measured first-reply slots)

**Decision: M40.**
- log-LR of M40 against M32 (31.76 ms tour) is 91.7; against H_T32_D40, 84.2; against H_T42_D32, 70.8. The threshold was 3.0.

| Model | First opportunity | Second | Early off-model | Late |
|---|---|---|---|---|
| M40 | 40 | 3 | 4 | 1 |
| M32 | 5 | 2 | 40 | 1 |

This selects among four pre-specified models. It does not measure the clock.

## P1b. Receiver timeout and scan dwell: **model-derived** from the measured observations

These are parameter estimates of the step model fitted to measured first-reply slots, not direct measurements of receiver internals. The profile region is approximate, not a calibrated CI.
- **Initial loss timeout T0:** within about 36–46 ms. **Scan dwell D:** within about 37.5–46.5 ms (95 % profile region, 0.25 ms grid). Both exclude 31.76 ms.
- **Plateau:** the maximum-likelihood plateau is a diagonal band along **T0 + D ≈ 78–84 ms**, depending on the grid. The data constrain the time of the receiver's second step after loss much more tightly than they constrain T0 and D separately.
- The earlier fitted values (41.7 / 39.7) lie on the plateau.
- The script's single "best" point (36 / 42) is just the plateau's first grid point and carries no meaning on its own.
- The pre-registered aim of estimating T0 and D separately was achieved only partly. The regions are wider than the simulated median (7.5 / 8 ms).

## P2. Model under the V13 traversal (ASC sessions, 32 trials)

**Decision: M40.** log-LR is 59.8 against M32, 57.8 against H_T32_D40 and 51.5 against H_T42_D32. 27 of 32 first replies fell at the first opportunity.

TABLE sessions alone: M40 (log-LR 30.4 / 26.7 / 19.4).

First-opportunity share (descriptive): T 13/16, A 12/16, N 15/16. The A−T difference is −0.06, permutation p = 1.0.

## P3. Blackout recovery, V13 traversal minus V11 traversal (capped latency, block statistic)

**Decision: INCONCLUSIVE. There is no statistically detectable difference.**
- A − T = **−1.2 ms**, exact permutation p = 0.875 (256 relabelings, 8 blocks).
- **90 % CI −9.2 to +6.8 ms; 95 % CI −11.7 to +9.3 ms.**
- The 90 % CI crosses the −7.94 ms equivalence bound, so equivalence is **not** established.
- **Anchor-standardised sensitivity** (7 of 16 cells usable): −0.3 ms, 90 % CI −8.3 to +7.2, 95 % CI −13.6 to +9.2; p = 0.875; INCONCLUSIVE.
- **Uncapped sensitivity:** identical to the capped result, because no trial reached the cap.

## Negative control (N − A, identical RF)

**The negative control passed its pre-registered check.** N − A = −3.7 ms, p = 0.39 (90 % CI −10.5 to +3.8 ms; 95 % CI −11.7 to +5.8 ms), so it was not `DIFFERENT`. The model decision for N alone (M40) matches A + N, so P3 was not voided.

One run of the control does not establish the pipeline's false-positive rate.

## Anchor balance (measured; anchors are not controlled)

| Label | 24 | 39 | 55 | 71 |
|---|---|---|---|---|
| T | 1 | 3 | 4 | 8 |
| A | 2 | 1 | 3 | 10 |
| N | 4 | 3 | 2 | 7 |

Anchor 71 dominated (25 of 48), more than the simulation predicted (3.4–5.1 per label × anchor). The chained recoveries favoured 71. Only 7 of 16 (gap × anchor) cells had both A and T.

## Exploratory (not pre-registered): `derived/exploratory_clock_penalty.json`

**D1.** Across the Stage 2 plateau (0.5 ms grid, 123 points), the step model's V13 − V11 **anchor-only** loss difference (selectors 1–3) takes two values:
- **+15.9 ms** where T0 ≥ about 40 ms;
- **−7.3 ms** where T0 ≤ 39.5 ms (61 % of plateau points).

**Stage 2 alone does not determine the sign of the single-channel penalty.**

**D2.** The 519 earlier retain-one trials, which were the original fitting data, are matched at the first opportunity:
- up to 404 times on plateau points with T0 ≥ 40;
- at most 370 times with T0 ≤ 39.5.

They therefore lean toward the "V13 slower" branch. This is not a confirmation.

## Stage 3 trigger

P1 = P2 = M40, so the trigger did **not** fire. Stage 3 is not authorised in any case.
