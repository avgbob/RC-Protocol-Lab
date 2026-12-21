# Acceptance matrix

## Historical probes: original against candidate

The candidate column uses the ported probes (`tests/ported_probes.py`).

| Probe | `483d9e2` | `b5339e6` |
|---|---|---|
| Q1_default_timestamp_error_is_declared | FAIL | PASS |
| Q2_unique_fingerprints_without_shared_transmission | FAIL | PASS |
| Q2_counter_cycle_alias_disjoint_windows | FAIL | PASS |
| Q3_competitor_split_across_fixed_bins | FAIL | PASS |
| Q3_same_competitor_inside_one_bin | PASS | PASS |
| Q4_competitor_one_below_anchor_count_is_ignored | FAIL | PASS |
| Q5_monotone_step_is_reported | FAIL | PASS |
| Q5_counter_wrap_is_unwrapped_or_flagged_as_wrap | FAIL | PASS |
| Q6_interval_covers_truth_when_bound_holds | PASS | PASS |
| Q6_bound_violation_is_detected | FAIL | PASS |
| Q7_retune_consumer_checks_validity_interval | FAIL | PASS |
| Q8_gui_reads_drift_from_result | FAIL | PASS |
| Q8_gui_shows_validity_interval | FAIL | PASS |
| Q8_drift_has_explicit_status | FAIL | PASS |
| Q9_config_nan_error | FAIL | PASS |
| Q9_config_nan_tolerance | FAIL | PASS |
| Q9_config_inf_tolerance | FAIL | PASS |
| Q9_config_string_error | FAIL | PASS |
| Q9_config_bool_error | FAIL | PASS |
| Q9_config_negative_max_valid | FAIL | PASS |
| Q9_config_huge_tolerance | FAIL | PASS |
| Q9_boolean_timestamps | FAIL | PASS |
| Q9_megabyte_fingerprints | FAIL | PASS |
| Q9_missing_field | PASS | PASS |
| Q9_wrong_type | PASS | PASS |
| Q10_property_valid_implies_correct_mixed_streams | PASS | PASS |
| **Total** | **5 pass, 21 fail** | **26 pass** |
| New: the Q2 capture with a wider, still true, window | not applicable | **FAIL** (IA-01) |

## Independent adversarial cases

PHYSICAL: plausible at the bench. DEFENSIVE: software robustness. LIMIT: undetectable by any algorithm.

| Case | Kind | Guarantee tested | Result | Finding |
|---|---|---|---|---|
| A1_historical_60ms_window_7000 | PHYSICAL | no accepted result misses the truth when e, r and the exclusion window are all true | HELD |  |
| A1_historical_60ms_window_20000 | PHYSICAL | no accepted result misses the truth when e, r and the exclusion window are all true | HELD |  |
| A1_historical_60ms_window_59000 | PHYSICAL | no accepted result misses the truth when e, r and the exclusion window are all true | HELD |  |
| A1_historical_60ms_window_70000 | PHYSICAL | no accepted result misses the truth when e, r and the exclusion window are all true | BROKEN | IA-01 |
| A1_historical_60ms_window_200000 | PHYSICAL | no accepted result misses the truth when e, r and the exclusion window are all true | BROKEN | IA-01 |
| A2_same_payload_on_two_channels_300us | PHYSICAL | copies of one payload on two channels are not accepted as one transmission | BROKEN | IA-01 |
| A2_same_payload_on_two_channels_1000us | PHYSICAL | copies of one payload on two channels are not accepted as one transmission | BROKEN | IA-01 |
| A2_same_payload_on_two_channels_3970us | PHYSICAL | copies of one payload on two channels are not accepted as one transmission | BROKEN | IA-01 |
| A3_random_repeat_schedules_vs_oracle | PHYSICAL | no accepted result is wrong under random loss of a repeating schedule | HELD |  |
| A4_nonoverlapping_tight_window | PHYSICAL | captures sharing no instant are refused | HELD |  |
| A5_nonoverlapping_no_exclusion | PHYSICAL | captures sharing no instant are refused | HELD |  |
| B1_segment_interval_at_reference | PHYSICAL | the stated interval contains the true offset AT the segment midpoint | HELD |  |
| B2_offset_at_inside_validity | PHYSICAL | offset_at(t) contains the true offset at every t it accepts, when every declared bound holds | BROKEN | IA-03 |
| B3_toplevel_offset_over_toplevel_validity | PHYSICAL | top-level offset_us +- offset_uncertainty_us holds over top-level validity_interval_us | BROKEN | IA-03 |
| B4_interval_contains_bruteforce_feasible_set | PHYSICAL | at the reference time the stated interval contains every clock relation the solver finds feasible | HELD |  |
| B5_proof_term_r_times_e | DEFENSIVE | the containment proof holds at the declared limits (e=100 ms, r=1%) | BROKEN | IA-10 |
| B6_signs_and_partial_overlap | PHYSICAL | positive, zero and negative offsets with 50% overlap are recovered | HELD |  |
| B7_competitor_status_independent_of_clock_epoch | PHYSICAL | the same evidence gives the same status whatever the constant clock offset | BROKEN | IA-11 |
| C1_periodic_loss_every_2_slots | PHYSICAL | receivers that share NO transmission are never accepted | BROKEN | IA-02 |
| C1_periodic_loss_every_3_slots | PHYSICAL | receivers that share NO transmission are never accepted | BROKEN | IA-02 |
| C2_random_independent_loss | PHYSICAL | no accepted bind alignment is wrong under independent random loss | HELD |  |
| C3_two_bind_sessions | PHYSICAL | captures of two different bind sessions are never accepted | BROKEN | IA-02 |
| C4_boundary_frame_misclassified | DEFENSIVE | one misclassified boundary frame does not give a confident wrong slot | BROKEN | IA-13 |
| C5_clean_boundary_control | PHYSICAL | positive control: lossless captures resolve to the true slot | HELD |  |
| C6_clock_step_mid_capture | PHYSICAL | a receiver clock step larger than 4e is not accepted | HELD |  |
| C7_whole_slot_clock_step | DEFENSIVE | a clock step of a whole number of slots is not accepted | BROKEN | IA-12 |
| C8_constant_receiver_latency | LIMIT | a constant 300 us stamp latency in one receiver (declared bound 100 us) is detected | BROKEN | IA-16 |
| D1_malformed_values | DEFENSIVE | malformed values are never accepted and never raise | HELD |  |
| D2_order_duplicates_rollover_short | DEFENSIVE | disordered, duplicated, wrapped, too-short and empty input is refused | HELD |  |
| D3_failure_kinds_machine_readable | DEFENSIVE | internal failure, bad input and contradicted bounds differ in a machine-readable field | BROKEN | IA-06 |
| D4_refused_results_carry_no_positive_claims | DEFENSIVE | a refused or stale result does not carry established identity or an offset | BROKEN | IA-09 |
| D5_result_is_self_describing | DEFENSIVE | a valid result records its bounds, input hashes and truncation | BROKEN | IA-07 |
| D6_valid_needs_checkable_provenance | DEFENSIVE | 'valid' cannot be reached by passing True and a one-character provenance | BROKEN | IA-08 |
| D7_deterministic_and_pure | DEFENSIVE | identical input gives identical output and inputs are not modified | HELD |  |
| D8_resource_limits | DEFENSIVE | worst-case inputs finish in < 2 s; the 2048 live window in < 0.25 s (its evaluation cadence) | HELD |  |
| D9_late_record_just_after_wrap | DEFENSIVE | one late record after a counter wrap does not jump the clock by 71 min | BROKEN | IA-14 |
| D10_normal_wrap | PHYSICAL | an ordinary 32-bit wrap is unwrapped | HELD |  |

## Requested scenarios and where they are covered

| Scenario | Cases |
|---|---|
| Known, positive and negative offsets | B6, B1 |
| Drift, differing clock rates | B1–B4 |
| Quantization and jitter | B1, B4, C2 |
| Missing packets, asymmetric loss | A3, C1, C2 |
| Duplicate observations | D2 |
| Repeated payloads | A1–A3, D8 |
| Periodic patterns | A3, A4, C1 |
| Equally or slightly less supported competitors | ported Q3, Q4 |
| Bin boundaries | ported Q3 |
| Short captures | D2 |
| Nonoverlapping captures | A1, A4, A5, C3 |
| Same contents, different transmissions | A1, A2, C1, C3, real cross-session pairs |
| Partial overlap | B6 |
| Out-of-order records | D2, D9 |
| Rollover and discontinuities | C6, C7, D2, D9, D10 |
| Malformed input | D1 |
| Extreme valid parameters | B5 |
| Large captures and limits | D8 |
