# Findings: two-receiver alignment v2 (`b5339e6`)

Severity follows the acceptance policy. **Accepted** means status `valid` or `conditional`. Case IDs refer to `results/adversarial.json`; failing inputs are in `fixtures/`. Nothing in the candidate was changed.

## BLOCKER

### IA-01: a repeat that nobody observed defeats the alias check (AR-01 returns through the exclusion window)

- **Where:** `alignment.py`, `_align`, the `min_rep` check.
- **What:** the engine refuses when a fingerprint is *seen* repeating inside the exclusion window. If a payload repeats but each receiver hears only one copy, `min_rep` is infinite and the check passes.
- **Shown (A1):** the historical 60 ms capture, with a true exclusion window of ±70 ms around the true offset, gives **`valid`, 60,500 ± 21 µs; truth 500 µs**. At ±59 ms or narrower it is refused.
- **Shown (A2):** each payload is sent on channel A and again 300, 1,000 or 3,970 µs later on channel B, with one receiver on each. All three give **`valid`**, wrong by 307, 996 and 3,965 µs, with stated uncertainties of 10–21 µs. The exclusion window is the narrow half-slot kind the bind code produces.
- **Contract violated:** `ALIGNMENT_CONTRACT_V2.md` says the interval is "mathematically guaranteed" if the timestamp bound, drift bound and exclusion window are true. All three were true here.
- **Reach:** the generic engine. Today's live path uses bind frames only, on one channel, so A1/A2 cannot occur there. Any use with receivers on different channels is exposed.
- **To close:** require a declared minimum same-payload repeat interval, with provenance and covering all channels. Refuse, or stay `conditional` on it, unless it exceeds the full window (2h + 4e).

### IA-02: the bind resolver accepts captures that share no transmission

- **Where:** `bind_alignment.py`, `_grid` and `resolve`.
- **Shown (C1):** the slot period is estimated from the data and never compared with the known ~15.9 ms. If receiver 1 hears even slots and receiver 2 odd slots, both fit a 31.8 ms grid and the boundary looks adjacent. Result: **`conditional`, wrong by 15.92 ms (one slot), zero shared transmissions**. The same happens with every third slot.
- **Shown (C3):** two different bind sessions 8 s apart give **`conditional`, wrong by 8.0 s**. "Both receivers observe the same session" is an assumption in the module docstring, but it is not listed in the result's `conditions` or provenance.
- **Supporting real data:** `resolve()` returned `resolved` for recordings from two *different aircraft* in different sessions (S03 and P51-R2). Only their different payloads stopped `align()` from accepting.
- **Plausibility:** C1 needs strictly periodic, complementary loss. No committed capture shows that, and 100,800 simulated runs with *random* loss (29–80%) gave 0 wrong results. C3 needs one receiver to miss a whole session. Both are uncommon, but the outcome is a confident false alignment.
- **To close:** check the fitted period against a declared nominal period. Report the same-session assumption as a condition, and require evidence for it, such as overlapping host-time ranges.

### IA-03: uncertainty is valid only at a segment's midpoint, but is reported for the whole interval

- **Where:** `alignment.offset_at`, top-level `offset_us` / `validity_interval_us`, and `alignTimelines` in `ui.html`.
- **At the midpoint the maths is right:** 0 misses in 3,750 accepted runs, and a brute-force solver agrees in 120 of 120 small cases.
- **Shown (B2):** `offset_at(t)` returns the midpoint interval unchanged for any `t` in the segment. With every declared bound true, it missed the truth in **7,465 of 299,481 queries**, by up to 95 µs. At crystal-like drift (47 ppm or less) misses are rare and at most 18 µs.
- **Shown (B3):** the top-level offset belongs to the *last* segment, but is paired with a validity interval covering *all* segments. It fails somewhere in that interval in **1,751 of 3,750** accepted runs.
- **Shown (GUI):** the timeline draws receiver 2's whole span with that one offset. For a 32 s capture at 47 ppm, the start is drawn **1,482 µs** off against a stated ±201 µs. The caption says "inside validity intervals only".
- **To close:** widen by r·|t − ref| in `offset_at`; re-scoring B2 that way gives 0 misses. Report the reference time with the top-level offset, and draw per segment.

## MAJOR

| ID | Finding | Evidence |
|---|---|---|
| IA-04 | **Automatic retune cannot fire in the real frame order, even if fully calibrated.** Alias exclusion needs A1 on both receivers; the monitor exits as soon as it sees the ACK, which precedes the first A1 by 47 ms in A048. The candidate's plan says calibration would enable the retune. It would not. | `integration.json` L2 |
| IA-05 | **After a retune, the evidence loses the frames that justified it.** `GuidedStep.finish` cuts by the receiver's *current* channel, so receiver 2's channel-28 frames are dropped. The live result was `valid`; the stored final result was `insufficient_evidence`, with 0 receiver-2 bind frames. Hidden today because nothing can be `valid`. | `integration.json` L3; `guided.py` |
| IA-06 | **Internal failure looks like bad input.** An engine crash, malformed input and contradictory observations are all `invalid`, with only free text to tell them apart. The GUI badge is identical. | D3; `gui_consumer.json` |
| IA-07 | **A `valid` result does not record what made it valid.** It omits the timestamp bound, the drift bound, input hashes and the code version. The experiment wrapper stores bounds and capture hashes, but the copies in the two capture records do not have them. | D5 |
| IA-08 | **`valid` is self-declared.** Passing `validated: true` with a one-character provenance is enough. Nothing links it to a calibration record. | D6 |
| IA-09 | **Refused results keep positive claims.** `invalid` and `insufficient_evidence` results can still say `transmission_identity.established: true`; `stale` results keep `offset_us`. A consumer reading fields without checking status is misled. | D4 |

## MINOR

| ID | Finding | Evidence |
|---|---|---|
| IA-10 | The containment proof omits an r·e term. It is worth 1,000 µs at the permitted limits, but 0.02 µs at the experiment's bounds. | B5 |
| IA-11 | The clustering gap uses a span that mixes the two clocks. With a 1-hour offset, the same evidence changes from `ambiguous` to `invalid`. Both refuse. | B7 |
| IA-12 | A receiver clock step of a whole number of slots is accepted. Contrived. | C7 |
| IA-13 | A boundary A0 decoded as A1 shifts the result by one slot. It needs a CRC-valid decode error. | C4 |
| IA-14 | A late record just after a counter wrap moves `Rolling` 71 minutes ahead. The existing `clock.unwrap()` handles this case. | D9 |
| IA-15 | Receiver 2's integrity check omits three counters that receiver 1's includes: `malformed_records`, `bad_byte_records`, `timestamp_discontinuities`. Not introduced by the candidate. | `experiment_live.finish` |

## INFORMATIONAL

- **IA-16:** a constant extra latency in one receiver cannot be detected from packet timing by any algorithm (C8: 300 µs injected, accepted, wrong by 299 µs). See `HARDWARE_CALIBRATION_PLAN.md`.
- **IA-17:** the candidate cites one capture for the A0→A1 order. There are **four** boundary recordings, and the order holds in all of them. In two, the gap at the boundary is four slots, which would make alignment ambiguous.
- **IA-18:** run directly on the candidate, the 26 original probes score 17/9, but that number means nothing: they omit required inputs, so most "pass" as `invalid`. Use `tests/ported_probes.py`.
- **IA-19:** `claude/gui-refinement` (`05154c5`) already contains this candidate unchanged, before acceptance.
