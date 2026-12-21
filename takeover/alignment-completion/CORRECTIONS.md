# Corrections and their regression tests (candidate, needs independent acceptance)

This is a substantive correction by a non-independent author: the session that reviewed Codex `483d9e2` also wrote this correction. **It is not self-certified.** It must receive a separate independent acceptance review (`INDEPENDENT_ACCEPTANCE_REQUEST.md`).

## What changed

| File | Change |
|---|---|
| `hopdiag-ng/host/capture_ng/alignment.py` | Rewritten as `hdng-alignment/2` |
| `capture_ng/bind_alignment.py` | New: SGF22 phase-order alias exclusion |
| `capture_ng/dual_alignment.py` | New: declared bounds, rolling windows, post-hoc evidence, host-time diagnostic |
| `capture_ng/experiment_live.py` | Monitor and evidence |
| `hopdiag-ng/app/ui.html` | Alignment display |
| Tests | Under `hopdiag-ng/host/tests/` |

Firmware, USBCTL3, preserved captures and other branches are unchanged.

## Finding → correction → permanent test

| Finding (frozen `483d9e2`) | Correction | Regression test(s) |
|---|---|---|
| **AR-01**: "unique" fingerprints accepted as shared transmissions; **false `valid` with a 60 ms error** | Packet identity and transmission identity are separate result sections. A correspondence counts as a shared transmission only inside an alias-exclusion window from independent evidence (`exclusion`). Without it, every result is `ambiguous`, even a single consistent offset. | **Mandatory negative control** `test_alignment_regressions.py::Q2_TransmissionIdentity::test_Q2_unique_fingerprints_without_shared_transmission`; `test_Q2_counter_cycle_alias_disjoint_windows`; `test_AR03_packet_identity_is_not_transmission_identity`; `test_alignment.py::test_unique_offset_and_no_drift_claim` |
| **AR-02**: fixed 100 µs bins hid a split competitor | Single-linkage clustering of pair offsets, with the gap = the largest disagreement the declared bounds allow (4e + 2·drift·span). There is no grid, so no bin boundary exists. | `test_Q3_competitor_split_across_fixed_bins` (asserts one cluster of 4 pairs); `test_Q3_same_competitor_inside_one_bin` |
| **AR-03**: a competitor with 9 vs 10 pairs was ignored | Any second cluster inside the exclusion window makes the result `ambiguous`, whatever its support (requirement 5). Without an exclusion window, every cluster is reported. | `test_Q4_competitor_one_below_anchor_count_is_ignored`; `test_AR03_single_pair_competitor_still_counts` |
| **AR-04**: +90 µs step averaged into one offset; 32-bit wrap mislabelled; epochs ignored | The engine requires strictly increasing, unwrapped times and names the cause on refusal. A step shows as two competing offsets, or as an empty interval (`invalid`, "clock step or bound violation"). Segments that cannot be joined within the drift bound are `invalid`. `Rolling` unwraps the 32-bit counter and restarts on a new clock epoch; `from_segment` refuses an epoch change. | `test_Q5_monotone_step_is_reported`; `test_AR04_step_between_segments_is_reported`; `test_Q5_counter_wrap_is_unwrapped_or_flagged_as_wrap`; `test_AR04_epoch_change_restarts_the_window`; `test_bind_alignment.py::Glue::test_from_segment_refuses_epoch_change` |
| **AR-05**: undeclared 10 µs default; bound violations accepted | `timestamp_error_us` and `drift_bound_ppm` are **required** `{value, validated, provenance}` objects, with no default. The offset is the intersection of per-pair intervals widened by the drift bound. An empty intersection, or neighbouring segments that cannot be joined, gives `invalid`. The experiment declares 100 µs: it covers A048's whole single-receiver grid residual range as if all of it were receiver error. It is marked an unvalidated assumption, not a measurement. | `test_Q1_default_timestamp_error_is_declared`; `test_Q6_interval_covers_truth_when_bound_holds`; `test_Q6_bound_violation_is_detected`; `test_AR05_experiment_bounds_are_declared_assumptions` |
| **AR-06**: no consumer enforced validity; `stale` never produced | `offset_at()` maps a time only inside an anchored segment and returns `stale` outside. `freshness()` marks a live result `stale` after 2 s without an anchor. The retune runs only on `valid`; a `conditional` result never authorises it (`authorises_automatic_action`). | `test_Q7_retune_consumer_checks_validity_interval`; `test_experiment_dual.py::test_conditional_alignment_never_retunes`; `test_alignment.py::test_freshness_marks_stale`, `test_bounded_validity_does_not_claim_long_extrapolation` |
| **AR-07**: drift unavailable only as `null`; GUI hardcoded it | `drift` is an object: `unavailable` with a reason, or `bounded` with an interval in ppm. A point estimate is never given, so `drift_ppm` stays `null`. The GUI reads the object and shows the validity intervals. | `test_Q8_drift_has_explicit_status`; `test_Q8_gui_reads_drift_from_result`; `test_Q8_gui_shows_validity_interval`; `test_alignment_gui.py` (5 browser tests) |
| **AR-08**: NaN/inf/bool/str configuration accepted or crashed; MB fingerprints | Every number must be finite and non-boolean, within `LIMITS`. Bound and exclusion objects must have exactly the required keys. Fingerprints are at most 256 characters; timestamps are exact ints. `align()` never raises: an internal error becomes `invalid`. The monitor wraps everything; a failure sets `monitor_error`, which the GUI shows, and makes no retune. | `Q9_Inputs` (11 tests); `test_experiment_dual.py::test_monitor_failure_is_visible_and_fails_closed`; `test_alignment_gui.py::test_monitor_failure_is_visible` |
| **AR-09**: tests mirrored implementation assumptions | Property tests: "accepted ⇒ the interval contains the truth" over random mixed streams, under bounded errors, and over A048-derived two-receiver replays with loss and receiver-side wander. | `test_Q10_property_valid_implies_correct_mixed_streams`; `test_bind_alignment.py::test_property_never_wrong_under_random_loss`, `test_receiver_side_wander_is_covered_by_the_declared_bound`; `synthetic_validation.py` |
| **AR-10**: constant A0 payload means it can never align | `bind_alignment.resolve()` uses protocol phase order (A0 → A1 on one slot grid) to bound the slot shift. When neither receiver lost the boundary frame, the shift is unique, and an exclusion window of ±(P/2 − 4e) is produced (unvalidated). | `test_bind_alignment.py` (7 phase-order tests); `test_A048_A0_only_never_aligns` keeps the historical negative control |
| **AR-11**: unbounded monitor history became `invalid` forever after about 65 s | `Rolling` windows of 2,048 observations per receiver; evaluation at most every 0.25 s. The engine cap of 8,192 is explained in its refusal reason. | `test_AR11_rolling_window_bounded_and_engine_cap_explained` |

## Defects found in this candidate during its own testing (kept as tests)

- **Thin segments escaped the bound check.** A trailing re-anchoring segment with fewer than three pairs skipped the between-segment drift check, so a pair 75 µs off was accepted. Fixed: every segment is checked. Caught by `test_Q6_bound_violation_is_detected`.
- **Empty interval crashed the check.** A segment whose midpoint-referenced intersection was empty raised `TypeError`. Fixed: it now gives `invalid`, and `align()` has a last-resort `invalid` on any internal error.
- **Exclusion window too wide.** The first bind exclusion half-width (P/2 − 2e) was wider than a repeat interval shortened by timestamp error (P − 4e). Fixed to P/2 − 4e (`bind_alignment.py`).

## Preserved, not changed

- `takeover/alignment-repair/**` (Codex's documents and results).
- The 26 probes and their original results: `review_probes.py`, `results/probes_483d9e2.json`. By default the probes still load the frozen engine with `git show 483d9e2:…`.
- Codex's 14 engine tests, ported under the same names in `test_alignment.py`. Where the expected status changed, the docstring says why.
