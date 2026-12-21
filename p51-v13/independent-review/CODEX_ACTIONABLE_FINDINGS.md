# Prioritised findings for Codex

- **Review commit:** `76d1f7c`.
- **Post-pin commits:** `92f14ea` and `80a675f` were checked only for whether they close a finding.
- **Constraints:** no production firmware change, no flashing, no RF transmission, no merge. Each item names the exact source location and the test that shows it.

## P0: fix before any further aircraft run

**C1. Keep records while the host is disconnected, and stop calling every capture "data loss".**

*Location:* `SGF22_nrf24l01.ino` 90–96 and `diagnostic.py` `data_loss`.

*Problem:*
- `76d1f7c` discards the ring while `!Serial`.
- Records made at module start-up (IDENT, FLIGHT_START, RECONNECT) are therefore always lost, and LOG_OVERFLOW follows on connect.
- The recorder treats any overflow as data loss, so every capture is labelled "DATA LOSS DETECTED".
- RX07/RX08 run as instructed end with `identity=None`.

*Tests:* `test_DEFECT_records_before_port_open_mark_every_bind_capture_as_data_loss`, `test_DEFECT_rx07_rx08_procedure_cannot_produce_a_clean_reconnect_classification`.

*Fix:*
- Restore `if(!Serial) return;` from `bcb056c`.
- Count a line that was in flight at disconnect as dropped.
- Send `"\n"` on the first connected service.
- Recorder:
  - Treat a LOG_OVERFLOW, or an invalid line, before the first IDENT as "pre-capture" and report it separately from in-capture loss.
- Launcher:
  - For RX07/RX08, tell the operator to re-select the RX number after the capture has started, so `F35_init` runs with the port open.

*Status at `80a675f`:* still open.

**C2. The `80a675f` restoration created a new confound. Make the listening presets match V13's inter-A1 radio state.**

*Background:*
- `80a675f` correctly restores V13's A1 path for RX00/01/02/05.
- RX03/04/06 still power down after every A1: on TX timeout (line 734) and after the window (line 756).

*Problem:* RX02 versus RX03 now differs in two radio factors, listening **and** power state. RX03 versus RX04 inherits the same issue.

*Test:* `test_post_pin_80a675f_restores_v13_for_baselines_but_not_listen_presets`.

*Fix, listening presets only:*
- (a) On timeout, record it and do **not** call `TXRX_OFF`. V13 never interrupts an A1.
- (b) After the window, call `XN297_SetTxRxMode(TXRX_OFF); XN297_SetTxRxMode(TX_EN);`. This passes through power-down, the transition V13 uses for every transmission, and leaves PTX standby-II, V13's inter-A1 state.
- Never switch PRX→PTX without a power-down.

**C3. Make A1 completion observable in the exact-V13 presets without changing radio state.**

*Facts:*
- TX_DS of A1 #k stays latched until A1 #k+1's `TX_EN` clears it.
- In the exact path, nothing else touches STATUS.

*Change:*
- Read STATUS once (read only) at `CONFIRM_A1` entry, before `F35_send_bind`, for A1 #k−1.
- Read it once at the first `FLIGHT_SEND`, before `F35_send_control`, for the last A1.
- Record `A1_TX_LATCHED(index, tx_ds)`.

*Effect:* this replaces `80a675f`'s "deliberately_unobserved" with per-A1 evidence. The radio write sequence is identical to V13.

*Test:* `test_tx_ds_of_each_v13_a1_is_still_latched_at_next_callback` (14/14 latched; write list equal to V13).

*Recorder classes:*
- `latched` (completed within the slot)
- `not_latched` (no completion by the next slot: negative bind inference invalid)
- `unobserved` (logging off or capture boundary)

## P1: correct the analysis and add the missing instruments

**C4. Correct the service-call model and the documents.**

*Location:* `Multiprotocol.ino` 790–824.

*Problem:*
- The two-call loop sits inside the existing outer `Update_All` loop, which repeats while more than 900 µs remain.
- Service calls continue until 1,500 µs remain. Model: a maximum of 14 to 80 calls per 2,750 µs gap, depending on the assumed format cost.
- Wrong as a result:
  - "At most two `p51_service()` calls"
  - "Two such calls consume at most 1,000 µs"
  - "Maximum useful drain … one record per packet" (checkpoint at `80a675f`)
  - `test_maximum_record_rate_is_one_per_packet`

*The real deadline condition:*
- **A single** service call must take under 1,500 µs, minus interrupt time.
- Callbacks are never pre-empted, and the gate is checked before every call.
- So a call that meets this cannot make an RF callback late.

*Tests:* `test_DEFECT_more_than_two_service_calls_per_operational_gap`, `test_deadline_is_protected_only_while_one_service_call_stays_below_1500_us`.

*Model:* rewrite `test_scheduler_service.py` to model the outer loop and per-call costs.

**C5. Instrument what the acceptance criteria need.** All cheap, read-only counters, reported in LOG_METRICS:
- Max and p99 `p51_service` duration, from TCNT1 at entry and exit.
- Maximum callback lateness (TCNT1 − OCR1A at callback entry), plus a count of callbacks later than 10 µs.
- USB bytes accepted.
- Ring high-water mark.

Rename the current LOG_METRICS `a` and LOG_OVERFLOW `b`. They hold the maximum `p51_record` cost, not service time.

Emit LOG_METRICS and LOG_OVERFLOW every second while `dropped > 0`, even with records queued. Today both wait for an empty ring, and the model lost 2,117 records with 0 overflow records at an 8 kB/s host.

**C6. Disconnect mid-line.** Covered by C1:
- The in-flight record is lost uncounted.
- Its CDC prefix is spliced onto the next session's first line.

*Test:* `test_DEFECT_disconnect_mid_line_loses_record_uncounted_and_splices_next_capture`.

**C7. Add exactly one preset, RX09.** RX00's parameters with `TXRX_OFF` after each A1, which is the `76d1f7c` behaviour.

*Why:*
- It is the only contrast for H6, the inter-A1 power state.
- H6 is the only hypothesis with a measured effect on this aircraft family (calibration K=1).
- It costs no extra flash.
- Run it only if RX00 fails.

*Out of scope:* no other matrix expansion is justified.

## P2: recorder and documentation accuracy

**C8. Tail truncation.**

*Problem:* `complete_capture` is reported while records were still queued at the stop.

*Test:* `test_DEFECT_complete_capture_with_unsent_tail`.

*Fix:*
- Stop only after a LOG_METRICS with queue depth 0, or after an explicit end marker.
- Otherwise label the capture `complete_to_stop_time`.

**C9. Other reply lengths.**

*Problem:* an OP_REPLY with a CRC-valid length outside {0, 1, 255} is an RF observation, but the parser classes it as `format`, which sets data loss (`diagnostic.py` `parse_line`).

*Fix:* record it as an unusual reply instead.

**C10. Write down two semantics.**

- *`F35_elapsed`:* A0/A1_TX_DONE `b` is a scheduled offset on a 25 µs grid, not elapsed time.
- *First bind poll:* the send callback takes about 180 µs, measured. So the 125 µs first poll always runs about 55 µs late.

*Test:* `test_first_bind_poll_runs_late_because_send_takes_longer_than_125_us`.

**C11. Correct one detail in the fixed text.**

`80a675f` says `TXRX_OFF` "lowers CE". On STM32 `NRF_CE_off` and `NRF_CE_on` are empty (`Pins.h` 254–255), and CE is held active by the board.

This matters for the PRX→PTX question in C2: CE cannot be used to make that transition safe.

**C12. `verify_stage6.py` setup.**

It needs a `DIY-Multiprotocol-TX-Module` checkout as a sibling of the repository root, or it exits 1. Document this, or pass the path as an argument.

## Confirmed, no action

- **TXRX_OFF.** `76d1f7c`'s claim that `TXRX_OFF` keeps PWR_UP was wrong. `XN297_EMU.ino` 174–178 writes CONFIG=0. Corrected at `92f14ea`/`80a675f`.
- **Original gate starvation.** The 5,000 µs gate in `bcb056c` gave zero service during flight. Confirmed.
- **Fidelity of RX00–02 at `76d1f7c`.** They were not V13 positive controls. Confirmed: five radio differences, listed in `RADIO_STATE_TRANSITION_MATRIX.md` 7a. Restored at `80a675f`.
- **USB transport.** Nonblocking `usb_cdcacm_tx` is the right primitive. No new USB architecture and no binary record format are justified yet. Revisit binary records only if L-1 fails above about 300 µs.
- **Debug prints.** They are compiled out (`_MyConfig.h`), and the ACK string is absent from the binary.
- **USB in callbacks.** There is no USB and no formatting inside RF callbacks.
- **Sequence numbers.** Every drop leaves a sequence gap, and the recorder handles uint16 wrap.
- **Cold-start timing.** It does not explain diagnostic A1 failures. A cold A1 is the same start as every A0, and on this module that completes by about W509 (calibration).
