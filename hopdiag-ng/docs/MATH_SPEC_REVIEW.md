# Review of Grok's mathematical specification against the current implementation

Reviewed: `research/hopdiag-independent-audit` @ `0c3a311`
(`research/HOPDIAG_INDEPENDENT_AUDIT/HOPDIAG_RX_MATHEMATICAL_SPEC_FOR_CLAUDE.md`, `math_spec_reference/`).
Implementation: `research/hopdiag-ng-irx4-beta` (this branch).

This is a review only. Nothing from the specification has been ported, no engine behaviour has changed, and no sealed
acceptance material was read. Grok's 42 reference tests pass against Grok's own reference code ("Ran 42 tests … OK").

How the review was done:
- `tools/review_math_spec.py` feeds the reference tests' own synthetic inputs (Grok's generators, all emulated) into our
  functions where our interfaces allow it. Its output is in `results/math_spec_review_0c3a311/probe.json`.
- The remaining tests were mapped by reading the code.

Verdict key:
- **consistent**: our code gives the outcome the test requires.
- **partial**: same direction, but weaker or conservative.
- **DISCREPANCY**: our code gives a different outcome.
- **missing**: our code has no counterpart.

## Summary

| Area | Tests | Consistent | Partial | Discrepancy | Missing |
|---|---|---|---|---|---|
| A1 period inference | 01–11 | 05, 06 | 02, 03 | 01, 04, 07, 08, 10 | 09, 11 |
| A2 family stage | 12–16 | 15 | 16 | 13, 14 | 12 |
| A2 open-set scoring | 17–25 | 18 | 17, 20 | 19, 21, 22, 23, 24, 25 | — |
| A3 evidence dependence | 26–31 | — | 26, 27 | 28, 29 | 30, 31 |
| A4 experiment selection | 32–37 | — | 33, 34, 36 | — | 32, 35, 37 |
| A5 epistemic state | 38–42 | 39 | 38, 41 | 40 | 42 |

**Most important finding (test 25 / AC-M5).** For each of the 107 database entries, we built a best-case observation
from that entry's own cited values, then removed the entry from the database (the open set). Our ranking still
**named** some other protocol 14 times. The specification requires 0.

The 14 cases are near-twins in the database:

| Removed entry | Protocol named instead |
|---|---|
| BugMini | KN |
| CX10 | Q2x2 |
| Q2x2 | CX10 |
| E016H | Potensi |
| Potensi | E016H |
| MT99XX | MT99XX2 |
| MT99XX2 | MT99XX |
| MoFly | XK |
| XK | MoFly |
| V2x2 | SymaX |
| WL91x | MT99XX / MT99XX2 |
| ZSX | FX / Realacc |
| Test | EazyRC / MouldKg |
| Futaba | Futaba (two database entries share the name; the probe removed one) |

This is the strongest reason to adopt the specification's τ0 / open-set threshold. Until that is done, a named result
from `hyp.rank` must not be presented as an identification of an unfamiliar transmitter. The current product does not
claim this: the GUI and the report speak of the "leading candidate". C1 does not depend on naming.

## Per-test findings

### A1 period inference (`blindrf/analysis.period_estimate`, `passive/engine.period_runs`, `imports/flow.blind`)

| # | Spec requirement | Ours | Verdict |
|---|---|---|---|
| 01 | Duplicates removed before the MIN_FRAMES count | Exact duplicate timestamps are removed (`sorted(set(times))`), but there is no minimum on the distinct count. 4 distinct packets still give 6000 µs. | DISCREPANCY |
| 02 | dt = 0 burst is a duplicate | `flow.blind` drops dt ≤ 0 (DEF-21). The estimator de-duplicates. | partial: a duplicate is detected by time only, not by payload hash |
| 03 | A genuine 32-bit wrap is accepted | `period_runs` starts a new run at the wrap. No interval is invented, but intervals are lost (here no estimate at all). | partial (conservative) |
| 04 | Never an interval across a backward jump; nothing ≥ 2^31 µs | Engine path: consistent (a new run). Import path: `flow.blind` L148 masks with `& 0xFFFFFFFF`, so a backward step becomes 4,294,963,296 µs in the MEASURED "intervals" finding. It is excluded from the period candidate only by the 300–30000 window. | DISCREPANCY (import path), AC-M2 |
| 05 | Lattice recovers the period with misses, jitter and drift | 6000.64 µs ± 0.75 (truth 6000) | consistent (point estimate only, no lattice interval) |
| 06 | Largest lattice, not a subharmonic | 2999.91 µs (truth 3000) | consistent |
| 07 | Random arrivals → UNRESOLVED | A "period" of 9488 µs is returned for Poisson arrivals | DISCREPANCY: no significance test |
| 08 | A revisit interval is not the packet period | `flow.blind` names the shortest recurring class `packet_period_candidate` (DERIVED). On a hop-revisit capture this is the revisit time. | DISCREPANCY, AC-M3 |
| 09 | Two-channel harmonic is compatible | No harmonic-factor model | missing |
| 10 | The period null counts every period and factor | Our `packet_period_us` comparison is ±3 % with no null coverage | DISCREPANCY |
| 11 | Incompatible only within the honest L-set | No L-set | missing |

### A2 family stage (`hyp._compare`, `CHECK_MAP`, `CHECK_INIT`)

| # | Spec requirement | Ours | Verdict |
|---|---|---|---|
| 12 | Exact identity (poly, init, xorout, coverage) from emulated frames | We search polynomial and init (`fec_search`, `CHECK_INIT`), but not xorout or coverage as one identity. No XN297 scramble emulator in the hypothesis layer. | missing (as an identity) |
| 13 | A plain nRF24 CRC never admits XN297 | Against 42 XN297-check entries: 41 neutral, 1 support (XN297DP, which also cites the nRF24 hardware CRC). None is excluded. | DISCREPANCY, AC-M4 |
| 14 | Observed "no whitening" is never a support | `_compare("whitening")` returns **support** for all 5 entries citing `XN297_UNSCRAMBLED` | DISCREPANCY, AC-M4 |
| 15 | Polynomial only is family-ambiguous | Neutral (`poly_only` → None) | consistent |
| 16 | TI FEC or PN9 means CC2500; no CC2500 above 500 kbit/s | `rf_chip` / `fec` / PN9 contradictions exist. The rate ceiling is not applied as a family rule. | partial |

### A2 open-set scoring (`hyp.rank`)

| # | Spec requirement | Ours | Verdict |
|---|---|---|---|
| 17 | Q303 cannot win by survivorship | We have independent blocks and `FRAMING_BLOCK` (hypotheses/5), but no τ0 threshold. A sole uncontradicted sparse entry can lead. | partial |
| 18 | A missing database value scores 0 | A feature the entry does not cite is not compared (neutral) | consistent |
| 19 | Bit-rate tolerance max(0.15 %, 150 bit/s) | Exact set equality. Redpine cites 249,940; an observed 250,000 is a **contradiction**. | DISCREPANCY |
| 20 | Redpine excluded at Set 1 ACC-04 because of the hardware check | Excluded through the check / rate, but the reason recorded is not the family-admission reason | partial |
| 21 | Sync re-anchored after the preamble supports HoTT | No re-anchoring. `aaaa2c6e` vs cited `2c6e` is neutral (tail match). | DISCREPANCY |
| 22 | `dead7d7d` vs `7d7d` is a suffix collision (a contradiction) | Neutral (DEF-02 tail rule) | DISCREPANCY: the spec makes a short-word suffix a contradiction when the effective bits are few |
| 23 | Effective bits; repeated sync `d391d391` vs `d391` supports | Neutral | DISCREPANCY |
| 24 | KF606 per-TX-ID channels are not contradicted unless scanned | The cited channels are treated as fixed. 2423/2426 MHz **contradicts** KF606. | DISCREPANCY |
| 25 | Leave-one-out: 0 false names in the open set | 14 false names out of 107 (above) | DISCREPANCY, AC-M5 |

### A3 evidence dependence

| # | Spec requirement | Ours | Verdict |
|---|---|---|---|
| 26 | Coupled features are not double-counted | `FRAMING_BLOCK` groups framing features. Rate, length and frame length are still separate supports. | partial |
| 27 | Repeated identical cycles add no evidence | Our support count is per feature, not per capture, so repeats do not add. There is no explicit cycle de-duplication. | partial |
| 28 | Threshold formula and TIE_GROUP | Leading ties are reported as a list, not a tie group with a threshold | DISCREPANCY |
| 29 | Clamps and multipliers do not change decisions | The CHANCE clamp is still present | DISCREPANCY |
| 30 | Finite-sample bounds (Clopper-Pearson) | None | missing |
| 31 | Probability contract (no probability without a certificate) | We report no probabilities (counts and tiers only) | missing; nothing contradicts the contract |

### A4 experiment selection (`hyp.next_experiment`, `hdcoll/autoloop.py`)

| # | Spec requirement | Ours | Verdict |
|---|---|---|---|
| 32 | A discriminating probe beats a redundant repeat (EIG) | Rule-based property selection, no expected information gain | missing |
| 33 | Capability filter; INSTRUMENT_LIMITED stop | `feasible` filter and an instrument-limited class in the loop | partial: the stop reason vocabulary differs |
| 34 | Offline corpus-gap stop | We abstain with reasons, but have no CORPUS_GAP stop | partial |
| 35 | A revisit-factor probe resolves harmonic ambiguity | No harmonic model | missing |
| 36 | Indistinguishable candidates stop honestly | The loop stops after `stall_rounds`, with an abstention | partial |
| 37 | Repeated observation never collapses belief | No belief state to collapse; the loop does merge identical actions | missing (not applicable yet) |

### A5 epistemic state

| # | Spec requirement | Ours | Verdict |
|---|---|---|---|
| 38 | A corpus gap is never an experiment with zero frames | Capture records with 0 frames are classified as failed or insufficient, not as a corpus gap | partial |
| 39 | MEASURED needs a completed capture | The capture check and the acquisition record gate MEASURED | consistent |
| 40 | The importer defaults to IMPORTED_UNVERIFIED | We default to RECORDED with "origin not declared" (`flow.import_dump(provenance=)`) | DISCREPANCY (same intent, different vocabulary; Grok's acceptance integrity failures come from this) |
| 41 | Primary limitations gate naming | Instrument-limited verdicts block the follow-up from naming, but not `hyp.rank` itself | partial |
| 42 | The E/L/M axes cannot be conflated; L gates a measured period | No E0–E9 validator | missing |

## What this means for the order of work

**C1 does not depend on any of this.** The contributor collection needs:
- capture quality, which the capture check v2 already provides;
- control attribution;
- retained raw evidence;
- retries.

C1 makes no identification claims. The review changes nothing in the C1 acceptance test.

Small, local corrections that are safe to do in H0, before any port. Each has its regression test above:
1. **04 / AC-M2:** remove the `& 0xFFFFFFFF` masking in `flow.blind`. Form no interval across a backward step, and
   split the run there, as the engine already does.
2. **14 / AC-M4:** observed "no whitening" stops being a support for `XN297_UNSCRAMBLED` (neutral).
3. **13 / AC-M4:** a plain nRF24 identity (polynomial 0x1021, init 0xFFFF, no XN297 scramble found) contradicts
   entries whose only check is XN297. This needs the scramble result to be part of the observation. Until then, the
   ambiguity is recorded instead of supported.
4. **19:** bit-rate tolerance max(0.15 %, 150 bit/s).
5. **01 / 07:** a MIN_FRAMES gate on distinct packets, and UNRESOLVED when the start intervals are not on a lattice.
   This is the minimum the spec asks for, not the full lattice estimator.

These change identification outcomes. Each must be measured against the preserved Codex and Grok acceptance results
(`results/independent_acceptance_*`). They are not tuned against the sealed sets.

**Deferred to the full port** (after C1, as agreed): τ0 / open-set threshold and tie group (17, 25, 28), sync
re-anchoring and effective bits (21–23), per-TX-ID channel semantics (24), harmonic / L-set (08–11, 35), the EIG
planner (32–37), bounds and the probability contract (30, 31), and the E0–E9 validator (38–42).

**Questions for Grok** (no change made):
- Test 22: our DEF-02 rule treats a matching shorter tail as neutral. The specification makes `dead7d7d` vs `7d7d` a
  contradiction (suffix collision), and `aaaa7d7d` vs `7d7d` a support worth log10(256). Please confirm that the
  distinction is the effective-bit count of the leading bytes (preamble-like `aaaa` vs data-like `dead`), so our port
  does not encode a different rule.
- Test 25: the database holds two entries named Futaba. Leave-one-out by name and by entry give different counts.
  Which does AC-M5 intend?
