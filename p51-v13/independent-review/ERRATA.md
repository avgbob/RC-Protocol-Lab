# Independent review (pinned 76d1f7c): errata and test disposition

The reports in this folder are preserved as written for the review of `76d1f7c`. These corrections apply to them.

## Errata

| # | Where | Original statement | Correction |
|---|---|---|---|
| E1 | `LOGGER_TIMING_AND_INTEGRITY_AUDIT.md` §4; `MINIMAL_BENCH_VALIDATION_PLAN.md` U-1; `EXECUTION_RESULTS.md` E3 | "MODEL E3: drops start below about 16 kB/s of host drain" | **Model artifact.** `p51_sim.Sim.advance_host` truncated `dt × rate` to an integer on every call and discarded the fraction. Calls are frequent and small, so the effective host rate was far below the nominal one. With credit accumulating (fixed in `tests/p51_sim.py`), loss starts below about **10 kB/s**, the realistic stream rate: 9 kB/s lost 219 records in 20 s, 10 kB/s lost 1 (the tail in flight). See `logs/run_experiments_after_erratum.log`. |
| E2 | `MINIMAL_BENCH_VALIDATION_PLAN.md` U-1 | "Sustained accepted rate ≥ 15 kB/s" | Withdrawn. 15 kB/s is below the conservative 82-byte bound (about 21 kB/s). Replaced by U-1 ≥ 25 kB/s, measured as the post-pause backlog drain rate, plus U-2 (10 min of real full-reply traffic without loss). Derivation: `consolidated-build/P51_CONSOLIDATED_DESIGN.md` §8. |
| E3 | `MINIMAL_BENCH_VALIDATION_PLAN.md` T1/T3/T4 | Proposed a synthetic OP_REPLY flag, a forced-ACK flag and RX10 | Not authorised and not implemented. Full-rate and A1-path tests use real ACKs and replies (local F35, operator Stage B-4). The PRX→PTX question (T4) is untested on hardware. |
| E4 | `CODEX_ACTIONABLE_FINDINGS.md` C1 | "Restore `if(!Serial) return;` from `bcb056c`" | Refined in the implementation. Keeping the queue alone would let an earlier experiment's records occupy the ring and be read as the new experiment. The consolidated image keeps queued records only within one experiment: EPOCH at `F35_init` discards and counts the rest. A SESSION marker reports the backlog and the pre-connection drops. |
| E5 | `CODEX_ACTIONABLE_FINDINGS.md` C3; `P51_INDEPENDENT_ARCHITECTURE_AUDIT.md` | "write sequence identical to V13" | Register **writes** are identical (now executed against the real sources). The passive STATUS reads (14) and the record enqueue add CPU time inside callbacks, so timing is **not** identical. |
| E6 | `RADIO_STATE_TRANSITION_MATRIX.md` §7d, "Proposed" row; `CODEX_ACTIONABLE_FINDINGS.md` C2 | Implied listening presets would match the exact presets once the inter-A1 state is restored | Listening still adds polling callbacks, an RX window, a µs power-down blip and a later start of PTX standby. RX03 versus RX02 is not a one-variable contrast (`consolidated-build/P51_CONSOLIDATED_DESIGN.md` §5). |
| E7 | `test_p51_independent.py` `test_hypothetical_prx_to_ptx_failure_reproduces_historical_confirm_listen_pattern` | — | A model that *assumes* the failure mechanism reproduces the 1/13 pattern. That is consistency, not evidence that the mechanism occurred. The historical CONFIRM_LISTEN source and export are still unavailable. |
| E8 | `RADIO_STATE_TRANSITION_MATRIX.md` §8 | The F35 K=1 result discussed alongside P-51 H6 | K=1 is a single F-35 flight-phase measurement. It does not establish that the same mechanism explains any P-51 binding failure. |
| E9 | `LOGGER_TIMING_AND_INTEGRITY_AUDIT.md` §1 E1 | "14–80 calls per gap" | A Python model under assumed costs. The executed-source harness confirms more than two calls per gap. The absolute counts depend on unmeasured costs. |

## Characterisation tests (`tests/test_p51_independent.py`)

This suite models **76d1f7c** in Python. Its `test_DEFECT_*` tests still pass because they describe that commit. They are **not** evidence that anything was fixed.

The fixes are asserted against the real consolidated source in `../host-harness/test_firmware_harness.py`:

| Characterisation test (76d1f7c) | Disposition | Regression test on the consolidated source |
|---|---|---|
| `test_DEFECT_records_before_port_open_mark_every_bind_capture_as_data_loss` | fixed (C1) | `test_late_connection_keeps_init_records_and_reports_precapture`, `test_late_connection_with_full_ring_reports_precapture_drops_not_capture_loss` |
| `test_DEFECT_rx07_rx08_procedure_cannot_produce_a_clean_reconnect_classification` | fixed (C1) | `test_late_connection_keeps_init_records_and_reports_precapture` (RX07), `test_reconnect_only_presets_never_bind` |
| `test_DEFECT_disconnect_mid_line_loses_record_uncounted_and_splices_next_capture` | fixed (C6) | `test_disconnect_mid_line_is_counted_and_stale_prefix_is_isolated`, `test_disconnect_during_capture_is_in_capture_loss` |
| `test_DEFECT_overflow_report_is_deferred_while_replies_continue` | fixed (C5) | `test_sustained_backpressure_loss_visible_while_queue_never_empties` |
| `test_DEFECT_complete_capture_with_unsent_tail` | fixed (C8) | `test_tail_verified_only_after_drained_metrics`, `test_bench_recorder.test_drains_until_tail_verified` |
| `test_DEFECT_pinned_recorder_reports_exact_v13_baseline_as_unverified` | fixed (`80a675f`, then replaced by C3) | `test_passive_completion_indices_and_final_a1`, `test_passive_completion_reports_not_completed` |
| `test_DEFECT_more_than_two_service_calls_per_operational_gap` | not a defect in firmware behaviour; the *documentation and model* were wrong (C4) | `test_service_call_count_is_bounded_by_time_not_two`; `test_scheduler_service.test_actual_outer_loop_offers_more_than_two_calls` |

## Build fidelity (found by the operator on hardware, 6673e126)

Every image built by this review and by Codex was produced from a translation unit that did not compile every buildsrc change:
- 7298e090, 0d42c629 and 6673e126 were all built with the pre-R2 `build_manual.amalgamate()`.
- That function took `Multi_Protos.ino` and all other `.ino` files from the stock template. Only `loop()` and the SGF22 section came from buildsrc.

The review's rebuild checks proved **reproducibility, not source fidelity**. Its "byte-identical" statements compared source files, not compiled sections. Its option-metadata tests read source text, and the host harness compiles buildsrc directly, so neither could see the omission.

The details are in `../consolidated-build-r2/BUILD_FIDELITY_AUDIT.md`:
- the root cause;
- a per-file audit of every historical unit;
- the fix (`f8055a8`);
- the tests that inspect the generated unit, the preprocessed unit, the ELF table and the image.
