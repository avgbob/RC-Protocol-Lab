# C1–C12 disposition against the branch tip `d6c4fbf`

The C1–C12 findings come from `independent-review/CODEX_ACTIONABLE_FINDINGS.md`, written for `76d1f7c`.

- **"At d6c4fbf":** the state of the Codex branch tip before this work. Line numbers refer to `d6c4fbf:p51-v13/buildsrc/Multiprotocol/SGF22_nrf24l01.ino` (SGF22) unless another file is named.
- **"Now":** this branch. Line numbers refer to the consolidated `SGF22_nrf24l01.ino`.
- **Regression tests** run the real source (`host-harness/test_firmware_harness.py`) unless noted.

| ID | Finding | At d6c4fbf | Disposition | Now (location; regression test) |
|---|---|---|---|---|
| C1 | Records produced before the port opens are discarded; every capture reads DATA LOSS; RX07/08 lose IDENT | **Confirmed.** SGF22 99–104 discard on `!Serial`; `diagnostic.py` `data_loss` on any overflow. Also MEASURED by the operator: 19 drops, identity not captured. | **Resolved** | Queue kept while disconnected (216–226). SESSION marker with backlog, pre-connection drops and reason (244). EPOCH at `F35_init` discards an earlier experiment's records (136–155). Recorder: `ConsolidatedProgress` (diagnostic.py 226–). Tests: `test_late_connection_keeps_init_records_and_reports_precapture`, `test_late_connection_with_full_ring_reports_precapture_drops_not_capture_loss`, `test_new_experiment_discards_and_counts_old_records`, `test_menu_navigation_epochs_inside_one_capture` |
| C2 | Listening presets power down between A1s, unlike the restored exact presets | **Confirmed.** SGF22 750 (`TXRX_OFF` on timeout) and 772 (after the window) | **Resolved, with documented residual differences** | Timeout: no power-down (963). After the window: `TXRX_OFF` then `TX_EN` (999). No PRX→PTX switch. Tests: `test_listening_presets_return_to_powered_ptx_between_a1`, `test_listening_timeout_does_not_truncate_or_move_deadline`, `test_no_prx_to_ptx_switch_in_any_preset`. Residual differences: design §5. |
| C3 | A1 completion unobserved in the exact presets | **Confirmed.** SGF22 723 "TX_DS is deliberately unobserved" (80a675f) | **Resolved** | Passive STATUS read at the next A1 (914) and at the first flight send for the last A1 (1022). Records A1_TX_LATCHED. Tests: `test_passive_completion_indices_and_final_a1`, `test_passive_completion_reports_not_completed`, `test_exact_presets_reproduce_v13_register_writes`, `test_only_additions_are_status_reads_and_they_are_reads` |
| C4 | "At most two service calls" / "one record per packet" | **Confirmed** in `LOGGER_REVIEW_CHECKPOINT.md` lines 13 and 17, `test_scheduler_service.py` (`calls==2000`, `test_maximum_record_rate_is_one_per_packet`), and the `Multiprotocol.ino` 803–806 comment | **Resolved in documents and tests; the source comment is deferred** | Correction note prepended to `LOGGER_REVIEW_CHECKPOINT.md`. `test_scheduler_service.py` relabelled as a lower-bound model, with an `outer_loop=True` model added. Harness: `test_service_call_count_is_bounded_by_time_not_two`, `test_single_call_under_1500_us_never_makes_callback_late`. The `Multiprotocol.ino` comment is unchanged so that file stays byte-identical (connector file-size limit; patch in `CODEX_FINAL_HANDOFF.md`). |
| C5 | No service-time, lateness, throughput or high-water instruments; overflow deferred under load | **Confirmed.** Only `p51_log_max_us` (the enqueue cost) existed; LOG_OVERFLOW and LOG_METRICS were emitted only from an empty queue (115, 121). | **Resolved** | `p51_service` duration and p99 histogram (168), lateness in `SGF22_callback` (1055), LOG_TIMING and LOG_COUNTS every second ahead of the queue (275, 281), logging-off window frozen and reported once (OFF_*). Tests: `test_firmware_instrumentation_reports_modelled_costs`, `test_bind_first_poll_lateness_is_measured_as_structural`, `test_sustained_backpressure_loss_visible_while_queue_never_empties`, `test_live_transitions_suppress_then_report_off_window` |
| C6 | Disconnect mid-line: record lost uncounted; stale prefix spliced | **Confirmed.** SGF22 103 clears `line_len` with no count | **Resolved** | Counted as partial loss (SESSION raw, LOG_COUNTS c). SESSION line starts with `\n`. The recorder isolates lines before SESSION. Tests: `test_disconnect_mid_line_is_counted_and_stale_prefix_is_isolated`, `test_disconnect_during_capture_is_in_capture_loss` |
| C7 | RX09 cold-A1 contrast | Not present | **Implemented** (single added preset) | Table row 37; state `F35_CONFIRM_COLD_OFF` (1004). Tests: `test_rx09_differs_from_rx00_only_by_inter_a1_power_down`, `test_rx09_never_truncates_unfinished_tx`. It is not a pure one-variable contrast (design §6). |
| C8 | `complete_capture` with an unsent tail | **Confirmed.** `diagnostic.py` 201 | **Resolved** | Tail verified from the LOG_METRICS (depth, next seq) marker; `tail_unverified` otherwise; the recorder drains after `--seconds`. Tests: `test_tail_verified_only_after_drained_metrics`, `test_bench_recorder.test_drains_until_tail_verified` |
| C9 | OP_REPLY lengths outside {0,1,255} treated as corruption | **Confirmed.** `diagnostic.py` 27 | **Resolved for the consolidated stream**; the legacy parser is unchanged for older images | `parse_line(..., consolidated=True)` accepts 0–32. Counts `unusual_reply_lengths` and `crc_fail_replies`. Test: `test_unusual_but_valid_reply_is_an_observation_not_corruption` |
| C10 | Scheduled offsets vs elapsed time vs lateness vs TX_DS time vs response time | Not documented | **Resolved (documentation)** | design §9; `test_bind_first_poll_lateness_is_measured_as_structural` |
| C11 | "`TXRX_OFF` lowers CE" | **Confirmed** in `INDEPENDENT_AUDIT_FOLLOWUP.md` line 19 | **Resolved** | Correction prepended. Design §10 separates the source-level macro fact from the board-level statement. |
| C12 | `verify_stage6.py` needs a sibling checkout | **Confirmed.** It exited 1 without explanation. | **Resolved** | `P51_MULTI_REPO` override with a clear error. The provenance checks are unchanged. |

## Resolved by Codex before this branch, confirmed against `d6c4fbf`

| Item | Commit | Check |
|---|---|---|
| `TXRX_OFF` writes CONFIG=0 (the earlier claim that PWR_UP stays set was wrong) | 92f14ea / 80a675f text | `XN297_EMU.ino` 174–178 unchanged; HARNESS SPI log shows `20 00` |
| RX00/01/02/05 use V13's A1 path | 80a675f | HARNESS: SPI writes identical to V13 `0030585a` |
| Option field advertised only in the diagnostic build | 35b400c | `Multi_Protos.ino` 501–505 (source). **Not compiled into 0d42c629 or 6673e126** (pre-R2 amalgamation defect). First compiled in R2 (`e41004b8`); compiled-table tests are in `tools/test_build_fidelity.py`. |
| Option 1 discards queue, pending line and deferred overflow | 35b400c | Kept. Suppressed records are now counted, not silently zeroed. `test_live_transitions_suppress_then_report_off_window` |

## Rejected or unsupported

None of C1–C12 was found to be incorrect against `d6c4fbf`.

Two parts of the original recommendations were refined rather than applied as written (`independent-review/ERRATA.md` E4, E5):
- the plain `bcb056c` "keep on disconnect" behaviour;
- "identical to V13".

Three bench-plan proposals were dropped because they are out of scope: RX10, forced ACK and synthetic replies (ERRATA E3).
