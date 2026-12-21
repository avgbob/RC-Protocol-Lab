# Independent findings against the frozen Codex candidate `483d9e2`

**Scope.**
- Phase 2 of the alignment takeover.
- Subject: `codex/two-receiver-alignment-repair` at `483d9e249d7e3b7188720274df05f6162be8f3bc`. That branch is unchanged.
- Reviewer: a Claude session that wrote none of the Codex code.
- This document is committed **before** any correction.

**Evidence tags:**
- **[OBS]** read in source or data;
- **[REP]** reproduced by executing the frozen code;
- **[INF]** inference;
- **[HYP]** unverified.

**Probe harness.**
- `review_probes.py` loads the engine with `git show 483d9e2:…/alignment.py`, so the results cannot drift with later edits.
- Output: `results/probes_483d9e2.json`.
- Totals: **5 PASS, 21 FAIL** of 26.

## Phase 1: Codex's claims reproduced

| Claim | Result |
|---|---|
| 14 synthetic engine tests pass | [REP] `test_alignment.py`: 14 OK |
| Dual-receiver negative control | [REP] `test_experiment_dual.py`: OK |
| A048 replay gives 900 / 900 / 870 competing correspondences, all ambiguous, no retune | [REP] `iv_align_check.py --lab .` output is **byte-identical** to the committed `corrected_reproduction.json` |
| Combined regression 39 PASS, 2 inherited failures | Re-run on a clean `483d9e2` checkout; see `REGRESSION_483d9e2.md` |

**What Codex's work does right.**
- It removes IV-F016: decoded fingerprints replace raw-buffer equality.
- It refuses the A048 repeated-A0 replay [REP].
- It never reports a drift.
- It links the result to both capture hashes.

These findings are about what the engine still admits, not about that progress.

## Findings

### AR-01 (High): "independently unique" fingerprints do not establish shared transmissions (Q2)

**[REP]**
- Probe `Q2_unique_fingerprints_without_shared_transmission`:
  - payloads `id-0…id-5` are sent twice;
  - receiver 1 hears only the first cycle, receiver 2 only the second;
  - every fingerprint is unique on each side;
  - result: `valid`, offset **60,500 µs**; the truth is 500 µs (error = one payload cycle).
- `Q2_counter_cycle_alias_disjoint_windows`: a 16-packet counter cycle, with captures that **share no instant of time**. Result: `valid`, 160,500 µs.

**[INF] Why.**
- Uniqueness inside the observed windows says nothing about how often the transmitter repeats a payload outside them.
- Incomplete captures, which are the normal case under loss and late starts, can turn periodic payloads into "unique" ones.
- No count-based rule can separate a true offset from a whole-cycle alias. Only an independent coarse reference can, or a proof that each window covers the payload repetition period.

**[OBS] Prior art.** The repository already has that design: `hopdiag-ng/host/instruments/clockmap.py` pairs packets "inside a coarse window given by host receive times, which only resolve ambiguity and are never used as measurements". The live reader stamps every line with `host_t` (`capture_ng/reader.py`). `capture_ng/clock.py` builds per-receiver device↔host maps with a declared latency bound. The Codex engine uses none of this.

### AR-02 (Medium): fixed-width offset bins conceal a split competitor (Q3)

**[REP]**
- Four unique anchors at +500 µs.
- A competitor at +10,000 µs with the **same** support (4 pairs at 9,998, 9,999, 10,001 and 10,002 µs) falls in bins 9,900 and 10,000 at 2 pairs each.
- Result: `valid`.
- The same competitor placed inside one bin is detected (`ambiguous`).

**[OBS]** The outcome depends on the bin grid `(y-x)//tolerance_us`, not on the evidence. A very large `tolerance_us` collapses every candidate into one bin (AR-08).

### AR-03 (Medium): the competing-candidate rule is insufficient (Q4)

**[REP]** Ten unique anchors (the retune threshold) and a competitor with **9** pairs: `valid`.

**[OBS] The rule:**
- A bin is a competitor only if `n ≥ len(unique)` and it lies more than one bin away.
- "Comparable support" is undefined, and adjacent bins are always exempt.

**[INF]** Even a perfect count rule would not fix AR-01: alias candidates there have zero support.

### AR-04 (Medium): monotone timestamps conceal discontinuities; counter wrap makes a capture unusable (Q5)

**[REP] A +90 µs step** in receiver 2's clock between anchors returns `valid`:
- offset 545 µs, ±65 µs;
- the step is averaged into one offset and not reported.

**[REP] A 32-bit wrap** of the firmware counter returns `invalid` ("malformed or nonmonotone"):
- **[OBS]** `t_us` is `hal_micros()`, which wraps every 2^32 µs (71.6 min) (`hdrx.c:163`, `frames.decode_line`).
- `capture_ng/clock.unwrap()` exists but is not used by `_monitor_d`.
- Reader connection epochs are also ignored. After a module reset the restarted counter makes the result permanently `invalid` (fail-closed, but mislabelled).

### AR-05 (High): the default 10 µs timestamp error has no evidentiary support; bound violations are not detected (Q1, Q6)

**[OBS] The default is undeclared.**
- `timestamp_error_us=10` is a silent default.
- `caps/irx4-plus-hdng-rx.json` says the timestamp is "micros() when RX_DR is seen by polling, minus the payload airtime; polling interval and USB output add jitter (**not measured**)".
- The polling loop also services USB input and output (`hdrx_poll`).

**[REP] A048 data (single receiver).**
- The 916 A0 inter-arrival gaps deviate from multiples of the median period (15,919 µs) by **−21 to +33 µs**; p1/p99 = −10/+12.
- That spread combines transmitter scheduling and receiver polling, and cannot be split from one receiver.
- It is not compatible with a 10 µs per-timestamp bound unless the transmitter contributes at least 13 µs.
- So the 10 µs value is not supported. Equally, no value is validated by this data.

**[REP] Uncertainty interval.**
- When every error is within the declared bound, `2e + max residual` always contains the truth (2,000 random trials: 0 misses).
- So the interval is sound **conditional on the bound**.
- But the engine never checks that the data are consistent with that bound:
  - under the bound, |oᵢ − oⱼ| ≤ 4e must hold;
  - with 30 µs errors and the 10 µs default, **1,096 of 1,996** valid results had residuals larger than 4e;
  - **7** reported intervals missed the truth.
- **[INF]** The sound construction is to intersect the per-anchor intervals [oᵢ − 2e, oᵢ + 2e]. An empty intersection proves the declared bound false.

### AR-06 (Medium): offset validity is enforced by no consumer, because there is none (Q7)

**[OBS] The only automated consumer is the retune.**
- `status == 'valid' and shared_a0 >= 10`.
- It does not read the validity interval or the uncertainty.
- It runs at the moment of the result, so this is not exploitable today.

**[OBS] Nothing maps a receiver-2 time onto receiver 1.**
- Experiment step D's declared output `last_observed_a1_to_first_observed_ch21_frame_us_with_measured_clock_uncertainty` is computed nowhere in the code base.
- The `stale` status of `ALIGNMENT_CONTRACT.md` is never produced.
- The validity interval is reported, but nothing consumes it.

### AR-07 (Low): drift unavailability is not represented consistently (Q8)

**[OBS]**
- The engine sets `drift_ppm: null` with no status or reason.
- `ui.html:309` hardcodes "drift: unavailable" instead of reading the field.
- The GUI never shows the validity interval.
- The contract says "offset and drift may have different statuses", but no drift status exists.

### AR-08 (Medium): malformed configuration and adversarial inputs do not fail safely (Q9)

**[REP]**

| Input | Result |
|---|---|
| `timestamp_error_us=nan` | `valid`, uncertainty **NaN** |
| `tolerance_us=nan` or `inf` | `valid` |
| `timestamp_error_us='10'` | **uncaught TypeError**. In `_monitor_d` this ends the daemon thread silently |
| `timestamp_error_us=True` | `valid`, ±2 µs |
| `max_valid_us=-1` | `valid`, validity end before start |
| `tolerance_us=1e12` | `valid` |
| boolean timestamps | accepted (status `ambiguous`) |
| 1 MB fingerprints | accepted (`valid`) |

The `tolerance_us=1e12` case also disables competitor detection.

**[REP] (AR-11)**
- `_monitor_d` appends without bound. After 4,096 A0 (about 65 s at 15,919 µs; a step-D capture lasts up to 90 s, about 5,653 A0), `align()` returns `invalid: oversized` for the rest of the run.
- `align()` runs every 20 ms over the whole history while holding `self.lock`.

### AR-09 (Medium): the synthetic tests reproduce implementation assumptions (Q10)

**[OBS] What the 14 tests use:**
- zero-error rows, or ±3 µs with e = 5;
- competitors that always sit inside one bin;
- the default 10 µs;
- no case where fingerprints are unique per receiver but not shared;
- no property test of "valid ⇒ interval contains the truth";
- no unwrap case; no configuration validation beyond `≤ 0`;
- no adversarial size.

**[REP]**
- A property test over 3,000 random **overlapping** mixed streams found 0 wrong valid results among 707.
- So the common case works. The failures above need structures that the tests never generate.

### AR-10 (High, scientific): for the SGF22 bind stream, the method can never succeed (Milestone 2 objective)

**[REP]** A048 has **one** decoded A0 fingerprint across 917 frames (`c7953cbba5:a0090b8100080014`). The other decoded classes are 9 identical A1 frames, 1 ACK and 1 confirmation.

**[INF] Consequences.**
- Step D's retune condition (≥ 10 unique anchors) can never be met on hardware.
- The two-receiver study fails closed: safe, but not runnable.
- A048 replay proves this in simulation. It is not a defect of A048.
- The whole-period ambiguity (k × 15,919 µs) of a constant-payload stream can only be resolved by:
  - an independent coarse reference (host receipt times with a latency bound);
  - a uniquely identifiable transition seen by both receivers (the A0→A1 change, single-shot, so vulnerable to loss);
  - or a hardware time reference.
- None of these is validated today.

## Answers to the ten questions

| # | Question | Answer |
|---|---|---|
| 1 | Evidentiary support for the 10 µs default | **None.** A048 grid scatter −21 to +33 µs (TX+RX combined) contradicts it unless TX jitter ≥ 13 µs (AR-05) |
| 2 | Do three unique fingerprints identify the same transmissions? | **No.** Valid result with a one-cycle error (AR-01) |
| 3 | Can fixed bins split and hide competitors? | **Yes** (AR-02) |
| 4 | Is the competitor rule sufficient? | **No** (AR-03); counts cannot resolve AR-01 in principle |
| 5 | Can monotone timestamps hide discontinuities? | **Yes**: a +90 µs step is averaged; the wrap is mislabelled; epochs are ignored (AR-04) |
| 6 | Is the uncertainty interval justified? | **Sound only if the declared bound holds.** Bound violations go undetected; intersection is the correct form (AR-05) |
| 7 | Is offset validity enforced by every consumer? | There is no time-mapping consumer. The retune checks status and count only. The step-D outputs are never computed (AR-06) |
| 8 | Is unavailable drift represented consistently? | **No** status or reason; the GUI hardcodes it; validity is not shown (AR-07) |
| 9 | Do malformed or adversarial inputs fail safely? | **No** (AR-08, AR-11) |
| 10 | Do the tests establish the guarantees? | **No**; they test the cases the implementation was built for (AR-09) |

**Not reviewed here.** GUI visual design and the browser flows, beyond the alignment text. Those are checked in Phase 4.
