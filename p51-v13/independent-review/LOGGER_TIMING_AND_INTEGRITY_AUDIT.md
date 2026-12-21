# USB logger timing and integrity audit

Pinned review commit: RC-Protocol-Lab `76d1f7c`. Files reviewed:
- `SGF22_nrf24l01.ino` 41–139: `p51_record` and `p51_service`
- `Multiprotocol.ino` 745–827: `loop()`
- `contributor-kit/diagnostic.py` and `launcher.py`
- `LOGGER_REVIEW_CHECKPOINT.md`

Labels as in `RADIO_STATE_TRANSITION_MATRIX.md`. MODEL numbers come from `tests/p51_sim.py`. Its CPU costs (snprintf, Update_All, USB copy) and host drain rate are named assumptions, not MCU measurements.

## Summary

| # | Finding | Severity | Status at 80a675f |
|---|---|---|---|
| L1 | Records made before the port opens are discarded and reported as LOG_OVERFLOW. The recorder treats any overflow as data loss, so **every capture taken after module start-up is labelled DATA LOSS**. RX07/RX08 never record IDENT, RECONNECT or FLIGHT_START under the instructed procedure. This is a regression from `bcb056c`. | P0 | still present |
| L2 | The "at most two service calls per interval" bound is false. The two-call loop sits inside the existing `Update_All` loop, which repeats while more than 900 µs remain. The model shows a maximum of 14 to 80 calls per 2,750 µs gap, depending on the assumed format cost. | P1 (documentation and model) | still stated; the model test asserts "one record per packet" |
| L3 | The real deadline-safety condition: **one** `p51_service` call must take under 1,500 µs (minus interrupt time). With that, the logger cannot make an RF callback late, however many calls run. The "two calls = 1,000 µs" budget is not the binding constraint. | P1 | not stated |
| L4 | A disconnect while a line is partly sent loses that record without counting it. Its prefix stays in the CDC ring and is spliced onto the first line of the next session. | P1 | still present |
| L5 | LOG_OVERFLOW and LOG_METRICS are emitted only when the ring is empty. Under sustained replies with a slow host, thousands of records can be lost with **zero** overflow records. Sequence gaps still reveal the loss. | P2 | documented, unchanged |
| L6 | No instrument measures service time, callback lateness or USB throughput. LOG_METRICS `a` and LOG_OVERFLOW `b` report the maximum `p51_record` cost, which is easy to misread as service time. | P1 | unchanged |
| L7 | `complete_capture` can be reported while records produced before the stop were never transmitted (tail truncation). | P2 | unchanged |
| L8 | An OP_REPLY with a CRC-valid length other than 0, 1 or 255 fails the parser and sets `data_loss`. That is a real RF observation being classed as corruption. | P3 | unchanged |
| — | Confirmed correct: nonblocking `usb_cdcacm_tx`; partial-write handling; record boundary; sequence numbers allocated before the full check (every drop leaves a gap); the wrapped-negative guard; no USB or formatting inside RF callbacks; sequence wrap handled by the recorder. | — | — |

## 1. Scheduler structure: what the source does

SOURCE, `Multiprotocol.ino` 790–824:

```c
while((TIMER2_BASE->SR & TIMER_SR_CC1IF )==0)        // until the next RF deadline
{
    if(diff>900*2)                                     // > 900 us left
    {
        Update_All();
        for(service_count=0; service_count<2; ++service_count)
        {
            cli(); diff=OCR1A-TCNT1; sei();
            if((diff & 0x8000) || diff <= 3000) break; // > 1,500 us left, re-checked before EACH call
            p51_service();
        }
        ...
        diff=OCR1A-TCNT1;                              // loop again while > 900 us left
    }
}
```

**L2: the call count is bounded by time, not by two.**
- Each pass of the outer `while` runs `Update_All` and then offers two service calls.
- The loop repeats as long as more than 900 µs remain, and V13 itself calls `Update_All` repeatedly in a gap.
- So service calls continue until 1,500 µs remain.

MODEL E1 (RX07, reply every slot, 20 s):

| Assumed format cost | Calls per 2,750 µs gap (min / max) | Overruns |
|---|---|---|
| 50 µs | 68 / 80 | 0 |
| 120 µs | 48 / 74 | 0 |
| 250 µs | 12 / 66 | 0 |
| 500 µs | 3 / 48 | 0 |
| 1,000 µs | 2 / 14 | 0 |

- Most of these calls are idle: the queue is empty and `p51_service` returns at once.
- Drain capacity is far above one record per packet, so the useful throughput is higher than Codex modelled.
- `LOGGER_REVIEW_CHECKPOINT.md` ("offers at most two `p51_service()` calls"; at `80a675f`, "the maximum useful drain … is one record … per operational packet") and `test_scheduler_service.py` (`test_maximum_record_rate_is_one_per_packet`, `calls == 2000`) model a loop the firmware does not have.

**L3: the deadline argument.**
- A service call starts only if more than 1,500 µs remain.
- Callbacks run in the main loop, so nothing pre-empts them, and a callback can be late only if one service call (plus interrupts during it) lasts longer than the time left when it started.
- Hence a single call under 1,500 µs, interrupts included, can never make a callback late, whatever the number of calls.
- MODEL test `test_deadline_is_protected_only_while_one_service_call_stays_below_1500_us`, with `Update_All` cost randomised from 10 to 1,300 µs: a 1,480 µs service gives 0 overruns in 20 s; 1,600 µs gives 453.

Codex's 500 µs target therefore carries about 3× margin. "Two calls consume at most 1,000 µs" is not the relevant bound.

A separate exposure exists in V13 already: `Update_All` runs whenever more than 900 µs remain, so an `Update_All` longer than 900 µs makes the callback late with or without logging. The model reproduced lateness of up to about 380 µs from `Update_All` alone under the stress setting.

The original `bcb056c` gate starved the logger. It served only above 10,000 ticks (5,000 µs), and the longest operational gap is 2,750 µs minus callback time. Codex's P0 finding there is **confirmed**.

## 2. Event production (SOURCE)

| Phase | Records per slot | Maximum rate |
|---|---|---|
| Flight (all presets) | ≤1 OP_REPLY (only when RX_DR). Flight TX timeouts are not logged. | 251.9/s |
| A0 acquisition | A0_SEND, A0_TX_DONE or A0_TX_TIMEOUT, A0_LISTEN, ACK_EMPTY or A0_POST_ACK | 4 per 15.91 ms ≈ 251/s |
| A1, listening presets | A1_SEND, A1_TX_DONE, A1_REPLY, A1_ECHO_OK/BAD | 4 per 15.91 ms |
| A1, other presets at 76d1f7c | A1_SEND, A1_TX_DONE | 2 per 15.91 ms |
| Service | LOG_METRICS once a second when idle; LOG_OVERFLOW once the ring empties | — |

## 3. Line length (MODEL E2, formatting ported from lines 119–132)

| Event | Lines | Length (bytes, incl. `\n`) |
|---|---|---|
| OP_REPLY | 7,940 | 34–39 |
| A1_REPLY (6 raw bytes) | 23 | 43–45 |
| Every event | 8,090 | median 38, p99 39, max 45 |
| Synthetic worst case (all fields at maximum width) | — | **82** (agrees with Codex) |

- The 82-byte line needs a, b and c near 2³² together with a 13-character name and 6 raw bytes. No real event comes close; the largest field in practice is the `micros()` tick.
- **Real lines fit in one 64-byte chunk.** "An 82-byte event consumes both service calls" is true but does not occur.
- At 251.9 replies/s × 39 bytes, the operational stream is about **9.8 kB/s**, about half of Codex's 20.7 kB/s bound.
- The `n >= 92` guard (line 122) cannot trigger, because the longest prefix is 66 bytes. If it ever did, the dequeued record would vanish uncounted.

## 4. Record boundaries, partial writes, backpressure

- **Record boundary.** One record is dequeued, formatted and sent before the next. `line_pos` advances by what `usb_cdcacm_tx` accepted (`sent > chunk ? chunk : sent`). Correct.
- **Partial writes.** A full CDC ring returns 0 and the line stays pending. Correct, and it never waits.
- **Backpressure budget.** CDC ring 255 bytes plus 63 records ≈ 2.7 kB, about 260 ms of full-rate replies. MODEL E4: host stalls of 50–250 ms lose nothing; 300 ms loses 6 records; 1 s loses 182. Each case is reported by one LOG_OVERFLOW and by sequence gaps.
- **Host rate.** MODEL E3: drops start below about 16 kB/s of host drain. Real Windows CDC hosts are expected to be far faster, but that is unmeasured. This is acceptance criterion U-1 in the bench plan.

## 5. Disconnection and reconnection

`76d1f7c` added this to `p51_service` (diff `bcb056c..76d1f7c`):

```c
if(!Serial) { p51_log_dropped += (head-tail)&63; tail = head; line_len = line_pos = 0; return; }
```

**L1: records made before the host connects are destroyed. P0.**
- The module runs `F35_init` (IDENT and FLIGHT_START, or RECONNECT) at start-up, before the launcher can open the port.
- The first connected `p51_service` call then emits LOG_OVERFLOW.
- `Progress.data_loss` is true for any overflow record, so `stage()` returns "DATA LOSS DETECTED" and `recommendation()` says to repeat the run.
- MODEL E7 and tests `test_DEFECT_records_before_port_open_mark_every_bind_capture_as_data_loss` and `test_DEFECT_rx07_rx08_procedure_cannot_produce_a_clean_reconnect_classification`:
  - Bind capture with the module started before the port opened: `corrupt_or_overflow`, stage "DATA LOSS".
  - The same with `bcb056c` behaviour (records kept while disconnected): `complete_capture`.
  - RX07/RX08 run exactly as `launcher.py` instructs ("Power-cycle the P-51 … Do not start EdgeTX bind"): `identity_hex=None`, 756 OP_REPLY recorded, stage "DATA LOSS". The reconnect classification that 53e2978 added cannot be reached this way. Its unit tests pass because they feed hand-made lines that start at IDENT.

The `bcb056c` behaviour plus a recorder rule fixes this:
1. Keep queued records while `!Serial`. The ring is drop-newest, so IDENT, RECONNECT and FLIGHT_START survive.
2. Treat a LOG_OVERFLOW that arrives before the first IDENT as "history before capture", not as data loss.
3. For RX07/RX08, tell the operator to start the capture and then re-select the RX number. That re-runs `F35_init` with the port open.

**L4: a line in flight at disconnect.**
- `line_len = line_pos = 0` discards a dequeued, partly sent record without incrementing `p51_log_dropped`.
- Its first bytes are already in the CDC ring, and the host stopped reading, so they stay there.
- On reconnect they are delivered first and fused with the next new line.
- MODEL test `test_DEFECT_disconnect_mid_line_loses_record_uncounted_and_splices_next_capture`: the record's sequence number never arrives, the reported drop count is smaller than the true loss, and the second capture has an invalid spliced line.

Fix:
1. Count the in-flight line as dropped.
2. On the first connected service after a disconnect, send `"\n"` before anything else, so any stale prefix ends as its own line.
3. In the recorder, ignore an invalid line that comes before the first valid record of a capture, and record that it did so.

`Serial`'s truth value (USB configured and DTR) comes from the STM32F1 core. The core is not in the repository and was not checked here.

## 6. Overflow accounting and sequence integrity

- `seq` is taken before the full check (line 74), so every dropped record leaves a sequence gap. Sequence gaps are an independent and complete loss detector for the middle of a capture. MODEL test `test_temporary_backpressure_drops_and_reports_then_recovers`: (records produced − records received) equals the reported drop count exactly.
- **L5.** LOG_OVERFLOW is built only when `tail == head` (line 106). MODEL E3 at an 8 kB/s host: 2,117 records lost, **0** overflow records, 1,994 gaps. The recorder still flags data loss through the gaps, so this is a reporting delay, not silent loss. Emitting LOG_OVERFLOW once a second while `dropped > 0`, even with records queued, would bound the delay.
- `uint16` sequence numbers wrap about every 260 s at full rate. The recorder handles the wrap (`test_sequence_wrap_is_not_a_gap`).
- **L7.** Records still queued or in the CDC ring when the capture stops leave no gap. MODEL test `test_DEFECT_complete_capture_with_unsent_tail`: more than 10 records unseen, integrity `complete_capture`. Sending an explicit capture-end marker, or stopping only after the ring reports empty in LOG_METRICS, would close this.
- Trailing fragments (`launcher.py` marks the capture partial if bytes follow the last newline) were expected to be common, but the model did not reproduce that: with one line per USB packet, the host almost always holds whole lines. Low risk; the test was dropped.

## 7. Costs that cannot be derived from source

| Quantity | Status | How to measure without new hardware |
|---|---|---|
| `snprintf` plus checksum | Unmeasured. `build_manual.py` links `-lm -lgcc` with no `--specs=nano`. Whether full newlib or nano `vfprintf` is linked depends on the board package's default specs, which were not available. | Bracket `p51_service` with TCNT1 reads; keep max and p99 counters; report them in LOG_METRICS (L6) |
| `usb_cdcacm_tx` plus direct `vcomDataTxCb` | Bounded loops per the checkpoint's reading of the core; unmeasured | as above |
| USB CTR interrupt during RF callbacks | Copies ≤64 bytes to PMA. Can pre-empt SPI sequences inside callbacks, which run with interrupts enabled. Unmeasured; calibration lateness without logging was 1–2 µs. | Lateness counter at callback entry (TCNT1 − OCR1A), logging on versus off |
| `Update_All` | Pre-existing, unmeasured; gated at 900 µs | same lateness counter |

## 8. Reusing existing implementations, and binary records

- HOPDIAG-NG IRX4 (`irx4_rx.ino` 122–138) and the HOPDIAG transmitter use the same direct `usb_cdcacm_tx` primitive with a bounded flush and a drop counter. **No new USB architecture is warranted** (agrees with Codex).
- A bigger ring would not fix L1 or L4.
- Fixed-size binary records (about 28 bytes, no `snprintf`) would remove the largest unmeasured cost and about 30 % of the bytes. They would also need a new recorder parser and a new checksum convention.
- Formatting is already deferred to the main loop, outside RF callbacks. The per-call gate protects deadlines, and the real stream (9.8 kB/s) is far below even a conservative USB rate.
- **Recommendation: keep the text format.** Switch to binary only if the bench measurement shows a single service call above about 300 µs (5× margin to 1,500 µs) or measurable lateness with logging on.

## 9. Behaviour with logging enabled versus disabled

SOURCE: option 1 returns at the top of `p51_record` and suppresses LOG_METRICS. `p51_service` still runs and checks `Serial`.

MODEL test `test_logging_disabled_produces_no_records_and_same_radio_writes`: the radio register write sequence is identical with logging on and off; only CPU time differs.

Option 0 adds `p51_record` work inside callbacks before radio operations. A1_SEND, for example, is recorded before `F35_send_bind`, which shifts the payload write by the record cost. The size of that cost is reported (LOG_METRICS `a`) but has not been bounded on hardware.
