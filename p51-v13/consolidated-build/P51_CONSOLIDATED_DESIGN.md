# P51 consolidated bench image: design and evidence

- **Branch:** `claude/p51-diagnostic-corrective-implementation`, built on Codex `d6c4fbf` (branch `codex/p51-configurable-diagnostic-audit`).
- **Status:** bench-only, unvalidated on hardware.
- **Source changed:** `buildsrc/Multiprotocol/SGF22_nrf24l01.ino` only. `Multiprotocol.ino`, `XN297_EMU.ino`, `NRF24l01_SPI.ino` and `Multi_Protos.ino` are byte-identical to `d6c4fbf`. **R2 correction:** this holds for the source files only. The pre-R2 build never compiled `Multi_Protos.ino` from buildsrc, so image 6673e126 advertises SGF22 as OPTION_NONE. See `../consolidated-build-r2/BUILD_FIDELITY_AUDIT.md`.

**Evidence labels:** SOURCE (read from source), HARNESS (the real source executed on the host, `host-harness/`), MODEL (a Python-only model), MEASURED (hardware data already in the repository or reported by the operator), INFERENCE, HYPOTHESIS.

## 1. Record stream

The line format is unchanged: `P,<seq>,<tick>,<EVENT>,<a>,<b>,<c>,<raw hex>*<xor>\n`.

There are two kinds of line:
- **Ordinary records** go through the 63-record ring (`p51_record`) and consume a sequence number.
- **Marker lines** carry the sequence number of the *next* ordinary record and do not consume one. They are emitted ahead of queued records, so sequence numbers of ordinary records stay strictly monotonic.

| Event | Kind | a | b | c | raw |
|---|---|---|---|---|---|
| EPOCH | record | experiment number since boot | RX number | records of the previous experiment discarded undelivered | — |
| SESSION | marker | session number | backlog: records queued before the firmware saw the host | records dropped while no host was connected (current experiment) | `pp pp ee ee rr`: partial-line losses at the previous disconnect, epoch, reason (0 = USB connect, 1 = logging re-enabled) |
| LOG_METRICS | marker, every second | maximum `p51_record` (enqueue) µs | queue depth now | module option | — |
| LOG_TIMING | marker, every second | maximum `p51_service` µs in the interval | p99 upper bin edge of working service calls in the window | maximum callback lateness µs in the interval | — |
| LOG_COUNTS | marker, every second | USB bytes accepted (window) | records dropped (window) | partial-line losses (window) | `hw L1 L1 L2 L2 ee`: queue high-water, callbacks >100 µs late, callbacks >25 µs late, epoch low byte |
| OFF_TIMING | marker, once after logging is re-enabled | maximum service µs | p99 edge | maximum lateness µs (whole logging-off window) | — |
| OFF_COUNTS | marker, once after logging is re-enabled | callbacks >100 µs late | callbacks measured | records suppressed by option 1 | `L2 L2`: callbacks >25 µs late |
| A1_TX_LATCHED | record | A1 index | TX_DS set (1/0) | observation offset after the A1's scheduled start: 15910 (next slot) or 600 (RX09) | — |
| LOG_OVERFLOW | record (unchanged) | drops since the last report | maximum enqueue µs | 0 | — |

"Window" means the measurement window. The window restarts at every option 0→1 and 1→0 transition.

## 2. The six loss and attribution classes (C1, C6, C8)

| Class | Firmware mechanism | Recorder field (`ConsolidatedProgress`) |
|---|---|---|
| 1. Produced before the capture began | The queue is kept while `!Serial`. When full, the newest records are dropped and counted. SESSION reports the backlog (b) and the drops (c). | `precapture.backlog_delivered`, `precapture.dropped_before_connect`. One sequence gap of exactly SESSION.c after the backlog is pre-capture, not capture loss. |
| 2. Belonging to an earlier experiment | `F35_init` calls `p51_new_epoch()`, which discards everything queued or pending and reports the count in EPOCH.c. Old records cannot be mistaken for the new experiment or fill its ring. | `earlier_experiments` (epochs seen, discarded count). Evidence counters reset at each EPOCH. |
| 3. Lost during the active capture | Sequence gaps; LOG_OVERFLOW; LOG_COUNTS drop/partial increments; a later SESSION with reason 0 | `in_capture_loss`, `data_loss` |
| 4. Suppressed by option 1 | Codex's 35b400c discard path is kept; discarded and unrecorded records are counted | `suppressed_by_option1` (OFF_COUNTS.c), `logging_off_windows` |
| 5. Still queued at capture end | LOG_METRICS b gives the depth and its seq gives the first queued record. The tail is verified when records seq … seq+b−1 have arrived. The recorder keeps reading after `--seconds` until then. | `tail_verified`. `complete_capture` is not claimed without it (`tail_unverified`). |
| 6. Lost to a partial line or disconnect | A line in flight at disconnect is counted (`p51_partial_lost`, LOG_COUNTS c, SESSION raw). The next SESSION line starts with `\n`, so a stale CDC prefix ends as its own line. | Lines before the first SESSION: `stale_lines_before_session` and `earlier_session_records`, both counted and excluded, never silently ignored. Later invalid lines are corruption. |

**Interaction with option 1 (Codex 35b400c)**
- Option 1 still discards the queue, the pending line and any deferred overflow, and emits nothing, including no periodic lines. Discarded records are counted as suppressed, not dropped.
- On 0→1 the firmware ends the USB session.
- On re-enable it emits SESSION (reason 1), then OFF_TIMING and OFF_COUNTS. The recorder restarts sequence continuity there, so intentional suppression is never read as loss.

HARNESS tests in `OptionHandling` cover this.

## 3. Instrumentation (C5) and its cost

| Measurement | Where | Method | Overhead (INFERENCE, Cortex-M3 at 72 MHz, not measured) |
|---|---|---|---|
| Service duration | `p51_service()` wrapper | TCNT1 at entry and exit, `uint16_t` difference / 2 (valid below 32.7 ms). The maximum resets each report; the histogram of working calls has 8 bins (25 µs … 1,600 µs). | 2 register reads + about 10 instructions per call, under 1 µs. The histogram and maximum are included in the measured duration only for the next call. |
| Callback lateness | Start of `SGF22_callback()` | TCNT1 − OCR1A. `loop()` adds the return value to OCR1A only after the callback, so OCR1A is the deadline that fired. Includes the `TX_MAIN_PAUSE_on`/`tx_pause()` path, a few µs. The first callback after protocol init is skipped. | 2 register reads + compares, under 0.5 µs, inside every RF callback, with logging on and off |
| USB bytes, high-water, drops, partial | `p51_service`, `p51_record` | counters | 1 add each |
| Logging-off window | same counters | frozen at 1→0, reported once (OFF_*) | none while off: nothing is emitted |

**Timer wrap.** TIMER2 is 16-bit at 0.5 µs. Every difference is taken as `uint16_t` immediately, and a negative lateness (bit 15) is treated as 0.

**Interrupts.** TCNT1 reads are single 16-bit register reads, so no `cli()` is needed. USB interrupt time that lands inside a service call is included in its duration, which is what the deadline check needs.

**Effect on the logging-off comparison.** The lateness instrument runs in both modes and costs the same in both, so the comparison is not biased. The only remaining differences between option 0 and option 1 are:
- `p51_record` work inside callbacks;
- `p51_service` formatting and copy work in the gaps.

**Expected structural lateness.** The SEND path takes about 180 µs (MEASURED, calibration 5.3), longer than the 125 µs first bind poll. Bind polls are therefore 50–65 µs late by design. They count in "late >25 µs" but not in "late >100 µs" (HARNESS `test_bind_first_poll_lateness_is_measured_as_structural`).

## 4. Passive A1 completion (C3)

Every condition, verified against the source and then executed in the HARNESS:

| Condition | SOURCE | HARNESS |
|---|---|---|
| TX_DS stays latched after A1 | STATUS is written only by `XN297_SetTxRxMode` (`XN297_EMU.ino` 171–173) and `XN297_SendPayload` (247) | 14/14 latched |
| Nothing clears it before the observation point | In the exact path after A1: `F35_start_flight` (address registers only) or nothing until the next callback | as above |
| Reading STATUS changes no state | `NRF24L01_ReadReg` = R_REGISTER, no write | SPI write list identical to V13 (`test_exact_presets_reproduce_v13_register_writes`) |
| The next TX_EN clears it | `F35_send_bind` → `XN297_SetTxRxMode(TX_EN)` writes STATUS=0x70 | observation is made before `F35_send_bind` |
| Final A1 | read at the first `FLIGHT_SEND` before `F35_send_control` | `("FLIGHT_START",…), ("A1_TX_LATCHED",14)` |

**Classes:**
- `completed`: TX_DS was set at the observation point.
- `not_completed_by_observation_deadline`: TX_DS was clear at the point.
- `unobserved`: logging off, or capture boundary.

**Fidelity.**
- **Register writes:** identical to V13 (HARNESS; RX00/RX01/RX05 versus V13 `0030585a` with the same identity).
- **Additions:** one R_STATUS per A1, 14 in total.
- **Timing:** **not** identical. Each read costs about 2 SPI bytes at 4.5 MHz plus driver code (about 4–5 µs, INFERENCE from calibration 5.3), plus one `p51_record` in the callback. A1 start times are unchanged because they come from OCR1A. The payload write inside the A1 callback moves by those few µs.
- **Meaning:** TX_DS is transmitter-side completion only. It is not aircraft reception, acknowledgement, echo, binding or persistence.

## 5. Listening presets (C2), register level

At `d6c4fbf` RX03/RX04/RX06 called `TXRX_OFF` on an A1 TX timeout (line 750) and after the receive window (line 772). The radio was powered down between A1s, while RX00/01/02/05 stayed powered in PTX standby.

| Step | d6c4fbf | consolidated |
|---|---|---|
| A1 send | `TX_EN`, payload (from 0x00) | `TX_EN`, payload (from 0x02, as in V13) |
| TX_DS seen by poll | RX_EN (W STATUS=0x70, FLUSH_RX, CONFIG 0x02→0x03) | same |
| end of window | read, `TXRX_OFF` (W STATUS, CONFIG 0x03→0x00) | same, **then** `TX_EN` (W STATUS, FLUSH_TX, CONFIG 0x00→0x02) |
| TX_DS not seen by 600 µs | record, `TXRX_OFF` (power-down **during** a possibly running TX) | record only; radio stays PTX; completion re-read passively at the next callback |
| between A1s | CONFIG 0x00 | CONFIG 0x02 (PTX standby-II, CE active), as V13 |

**Checked in the HARNESS:**
- No PRX→PTX write in any preset (`test_no_prx_to_ptx_switch_in_any_preset`).
- With a 650 µs A1 radio: 28 timeouts, 28 later latches, A1 interval exactly 15,910 µs, inter-A1 CONFIG 0x02 (`test_listening_timeout_does_not_truncate_or_move_deadline`).
- The first flight frame is warm, as in V13.

**Residual differences from the exact presets.** These are why RX03 versus RX02 is **not** a one-variable contrast:
1. Up to 19 TX_DS polling callbacks.
2. The RX window: RX_EN, about 700 µs in PRX, R_RX_PAYLOAD.
3. A power-down of a few µs between `TXRX_OFF` and `TX_EN`. Matching CONFIG=0x02 does not prove identical physical state; the installed radio's behaviour across a µs power-down is unmeasured.
4. PTX standby starts about 1.2 ms after the A1 deadline instead of about 0.5 ms.
5. The RX address is set to the bind address with width 10.

## 6. RX09 (C7)

RX09 has RX00's identity, address/CRC, hop row and order, A0 path, A1 count, payload and A1 start times, and RX00's flight path. Its added register operations, checked in the HARNESS (`test_rx09_differs_from_rx00_only_by_inter_a1_power_down`):
1. One extra callback 600 µs after each A1 deadline, which reads STATUS (A1_TX_LATCHED c=600).
2. If TX_DS is set: `TXRX_OFF` (W STATUS=0x70, W CONFIG=0x00). Exactly 14 of each extra write, nothing else.
3. If TX_DS is not set: no power-down in that slot, so nothing is truncated. The radio stays PTX and completion is re-read at the next callback (`test_rx09_never_truncates_unfinished_tx`).
4. `F35_start_flight` register writes come after A1 #14's completion, and the first flight frame starts cold (CONFIG 0x00). RX00/V13 start it warm.

**RX09 therefore changes:**
- the inter-A1 state (and the first flight frame's start state);
- one callback per A1;
- the placement of the final address writes.

It is the designed contrast for H6. It is not a pure one-variable isolation. Run it only if RX00 fails, or if H6 needs a direct test.

## 7. Scheduler (C4)

SOURCE (`Multiprotocol.ino` 790–835, unchanged): the two-call block runs inside `while(!CC1IF) { if(diff>1800 ticks) { Update_All(); two calls; recompute } }`.

- The number of service calls per gap is bounded by time.
- Each call starts only above 1,500 µs, so a callback can be late only if **one** call (plus interrupts) outlasts the remaining time.

HARNESS:
- More than two calls per gap.
- No overrun at 1,450 µs per call with `Update_All` jitter up to 800 µs.
- Overruns at 1,700 µs per call with jitter up to 1,200 µs.

**A known inaccuracy remains in a source comment.** `Multiprotocol.ino` lines 803–806 still read "At most two 64-byte USB chunks per idle interval". The file was left unchanged so that its bytes stay identical to `d6c4fbf` (see the handoff for the one-line comment patch). The comment does not affect behaviour.

## 8. Throughput threshold, reconciled

| Quantity | Value | Basis |
|---|---|---|
| Realistic full-reply stream | about 9.9 kB/s incl. markers (OP_REPLY lines 34–39 B, 251.9/s) | HARNESS, real formatting |
| Conservative bound | 251.9 lines/s × 82 B + about 0.2 kB/s markers ≈ 21 kB/s | worst-case field widths; not reached by any real event, but kept |
| Host drain at which loss starts | about 10 kB/s, equal to the realistic stream | MODEL, corrected (see `independent-review/ERRATA.md`: the earlier "about 16 kB/s" was a truncation artifact) |
| Burst absorption | CDC 255 B + 63 records ≈ 2.7 kB ≈ 0.26 s of full-rate replies | SOURCE plus HARNESS (`test_temporary_backpressure_recovers`, 200 ms stall, 0 loss) |

**Acceptance (U-1).** The backlog drain rate observed after a deliberate host pause must be **≥ 25 kB/s**:
- that is 1.2× the conservative bound and about 2.5× the realistic stream;
- it is measured host-side from `chunks.jsonl` over a backlog of ≥ 2 kB.

**Assumptions.**
- The drain rate after a pause is the minimum of device service capacity and USB/host capacity.
- The bound must be met by both.

**What the threshold does not cover.** It shows neither that physical RF timing is safe nor that sustained full-rate capture works; U-2 (below) covers the second.

**U-2.** A sustained full-reply run (F35 bound to a diagnostic identity, or the contributor's P-51) shows 0 in-capture loss for 10 minutes.

The old 15 kB/s figure, 1.5× the realistic stream, is withdrawn: it is below the conservative bound.

## 9. Distinct time quantities (C10)

| Quantity | What it is |
|---|---|
| Scheduled offset | `F35_elapsed`, and the `b` of A0/A1_TX_DONE: the sum of callback return values on a 25 µs grid, relative to the slot deadline. Not elapsed time. |
| Actual elapsed time | Unknown from the log, except at `tick` (`micros()`, taken when a record is enqueued) |
| Callback lateness | TCNT1 − OCR1A at callback entry (LOG_TIMING c, LOG_COUNTS late counters) |
| TX_DS observation time | the scheduled offset of the poll or passive read that saw it. Completion happened at or before it. |
| Receiver response time | Aircraft reply timing. Only bounded, by the RX window (RX_EN at the TX_DS poll, RX settled about 130 µs later, window ends 700 µs after RX_EN). Calibration measured RX_DR visible 930–940 µs after SEND entry for flight replies. |

## 10. CE (C11)

- **SOURCE fact.** On STM32 builds `NRF_CE_on` and `NRF_CE_off` are empty macros (`Pins.h` 254–255). Every source-level CE operation in `XN297_EMU.ino` and `NRF24l01_SPI.ino` compiles to nothing.
- **Board-level claim.** That CE is held active on the IRX4 Plus comes from the F35 calibration report, not from an electrical measurement in this work.
- The statement "`TXRX_OFF` … lowers CE" (`INDEPENDENT_AUDIT_FOLLOWUP.md`, 80a675f) is corrected in place.
