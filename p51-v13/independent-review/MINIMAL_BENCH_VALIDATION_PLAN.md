# Minimal bench validation plan for the next bench-only P51 build

**Goal:** the fewest flashes, aircraft power cycles and actuations that can do three things:
1. Prove the build is timing-safe and records completely.
2. Prove it transmits exactly what it claims.
3. Then answer H2 → H1 → H6 in that order.

**Constraints**
- One flash of one image.
- No contributor testing.
- Propellers off or motors disconnected for every aircraft step.
- Stock transmitter off.

**Equipment**
- IRX4 Plus: the transmitter under test.
- FrSky Q X7: sets the RX number (preset) and the option (logging), and starts bind.
- USB diagnostic interface: the launcher.
- Logic analyzer on the IRX4's nRF SPI (SCK, MOSI, MISO, CSN). CE is not available: it is held active by the board.
- Optional: Sonoff CC2652P.
- Optional: the existing HOPDIAG tools.

Steps T1–T4 run with no aircraft; S1–S5 involve the aircraft. A1 always means the confirmation packet, never a step.

## 0. Build prerequisites (host only, before flashing)

### Firmware changes

These are bench-only firmware changes. Details are in `CODEX_ACTIONABLE_FINDINGS.md`.

**Recording**
- **C1 (keep records while disconnected).** Restore the `bcb056c` behaviour: keep queued records while `!Serial`.
- **C1 (in-flight line).** Count an in-flight line as dropped.
- **C1 (stale prefix).** Send `"\n"` on the first connected service.

**Radio-state fidelity**
- **C2 (listening presets).** In RX03/04/06:
  - Do not power down on an A1 TX timeout.
  - After the RX window, run `TXRX_OFF` and then `TX_EN`. This leaves PTX standby, V13's inter-A1 state, and never switches PRX→PTX directly.

**Observation**
- **C3 (passive A1 completion).** Add one read-only STATUS read:
  - at `CONFIRM_A1` entry, for the previous A1;
  - at the first `FLIGHT_SEND`, for the last A1.
- **C3 (record).** Record `A1_TX_LATCHED(index, tx_ds)`.

**Instrumentation**
- **C5 (counters).** Max and p99 `p51_service` duration in TCNT1 ticks.
- **C5 (lateness).** At every callback entry, lateness = TCNT1 − OCR1A. Keep the maximum, and a count of callbacks later than 10 µs. Exclude the structurally late first poll that follows a SEND.
- **C5 (traffic).** USB bytes accepted, and the ring high-water mark.
- **C5 (reporting).** Report all of these in LOG_METRICS. LOG_METRICS is emitted every second even while the queue is non-empty.

**Matrix**
- **C7 (RX09).** Add RX09: RX00's parameters with `TXRX_OFF` after each A1 (the `76d1f7c` behaviour). It needs no further flash.

### Host checks

Run all of these and keep the outputs:
- The existing stage 1–6 checks.
- `test_recorder.py` and `test_scheduler_service.py`.
- `tests/test_p51_independent.py`.

Every `test_DEFECT_*` test must now **fail**; invert each once its fix is confirmed.

Record the firmware SHA-256, size and the 24-byte signature.

## 1. Transmitter-only stage (no aircraft powered)

Each step uses the Q X7 and the module only, and the same single image.

### T1. Logger timing, logging on versus off

- **Setup:** RX07, aircraft off, so the module runs flight with no replies.
- **Sequence:** option 0 for 10 min, option 1 for 10 min, option 0 for 10 min (ABA).
- **Load:**
  - RX07 alone gives only LOG_METRICS load.
  - For record load, run the same ABA with RX03 left in bind with the aircraft off. That gives continuous A0 cycles of 3 records per 15.9 ms with long service gaps.
  - With no aircraft there are no OP_REPLY records. For flight-rate load, either add a bench-only build flag that records one synthetic OP_REPLY per slot, or treat step S1 below as the full-rate check.
- **Logic analyzer:** CSN plus MOSI, decoded as SPI.

### T2. USB throughput and backpressure

- **Throughput:** under full-rate record load (the synthetic flag, or step S1), keep the launcher reading for 10 min.
- **Pauses:** pause the host reader (suspend the process) for 200 ms and, separately, for 500 ms.
- **Disconnect:** close and reopen the port mid-run 5 times.

### T3. Confirmation transmission fidelity

Without an aircraft no ACK arrives. If the radio ends bind before an ACK, V13 goes straight to flight with no A1 at all, so the A1 path cannot be reached that way.

Two ways to drive it:
- **(a)** A bench-only "forced ACK" flag that treats A0 #3 as acknowledged and changes nothing after it.
- **(b)** Take the SPI trace during step S2 below, where the aircraft supplies the ACK.

Then:
- Decode the SPI transcript for every A1 slot of RX00, RX02, RX03, RX09.
- Compare it slot by slot with the transcript expected from `RADIO_STATE_TRANSITION_MATRIX.md` sections 5 and 7.
  - Equal register writes in order.
  - STATUS reads present only where C3 put them.
- Record the A1 payload-write times on the CSN trace.

### T4. PRX→PTX transition test (H6 mechanism; one run, no aircraft)

- A bench-only preset (RX10) or flag, with **no power-down** after the confirmation RX window or its timeout. That reproduces the hypothesised historical image.
- Use the forced-ACK flag from T3(a).
- **Pass/fail:**
  - Does A1 #2 onward show TX_DS (passive read)?
  - Does the SPI transcript show the payload write?
  - If the CC2652P is available: is there RF energy on 2,428 MHz (nRF channel 28)?
- This explains or excludes the historical 13 timeouts without any aircraft.
- This one is optional: skip it if no forced-ACK flag is accepted.

### Optional: CC2652P

Only with firmware that can report energy or packet detection near 2,428 MHz. Off-the-shelf 802.15.4 firmware cannot decode XN297 frames.

Use it only as an RF-presence check, for two things:
- One burst per A1 slot in T3/T4.
- Whether PTX standby-II between A1 slots emits any carrier. That would explain K=1 by jamming. It is cheap to check and was never measured.

### HOPDIAG tools

The HOPDIAG-NG receiver needs a second receive-capable module. With only one IRX4 Plus, HOPDIAG is used offline: re-parse the existing stock fixtures and the new `usb.raw` files.

## 2. Aircraft stage (minimal and ordered; stop at the first decisive outcome)

**Every step:** aircraft on the bench, propellers off; one aircraft power cycle; launcher started before the step.

**For RX07/RX08:** the operator re-selects the RX number *after* the capture is running, so `F35_init` runs with the port open.

| Step | Preset | Bind? | Question | Decisive outcome |
|---|---|---|---|---|
| S1 | RX08 (stock identity) | no | H2/H3: does V13's operational link work with the stored stock identity? | OP_REPLY > 0 ⇒ storage = 08 00 14, and hops/payload are right. 0 ⇒ storage unknown; check that the stock TX still controls the aircraft before going on. |
| S2 | RX00 (stock identity, exact V13, passive A1 read) | yes | Does unmodified V13 bind the P-51 at the stock identity? | Replies + surfaces ⇒ V13's bind sequence works; continue to S3. No ACK ⇒ acquisition problem; stop and analyse. ACK + 14 latched A1 + no replies ⇒ go to S2b. |
| S2b (conditional) | RX09 (cold A1) | yes | H6 | RX09 binds where RX00 did not ⇒ the inter-A1 power state matters. |
| S3 | RX01 (novel 09 00 13, same row and order) | yes | H1 | Replies + surfaces ⇒ the novel identity is accepted. Otherwise go to S4. |
| S3b | RX07 then RX08, each after a power cycle | no | Does the novel bind persist? | RX07 replies and RX08 does not ⇒ the new identity is stored. |
| S4 (conditional) | RX03, then RX04 | yes | H5 and the 50/51 echo under V13-equivalent radio state | 51 echo present or absent; grid effect |
| S5 (conditional) | RX02 | yes | H4 | 28 versus 14 |

Expected cost:
- **Without conditionals:** 4 aircraft power cycles and 2 bind attempts.
- **Worst case:** 8.
- **Flashes:** one.
- After any novel-identity attempt, restore the stock pairing with the stock transmitter before testing RX08 again.

## 3. Acceptance criteria (all must pass before any aircraft step counts)

### Logger execution time

| ID | Criterion |
|---|---|
| L-1 | Maximum `p51_service` duration ≤ 500 µs (Codex's target) over T1 and T2 together, including LOG_METRICS formatting. |
| L-2 | Hard limit: maximum ≤ 1,300 µs (1,500 µs gate minus 200 µs interrupt allowance). Any value above L-1 but under L-2 is reported, not failed. |
| L-3 | `p51_record` maximum (LOG_METRICS `a`) ≤ 20 µs. |

### RF callback lateness

| ID | Criterion |
|---|---|
| R-1 | Excluding the post-SEND first poll, maximum lateness with logging on ≤ maximum with logging off + 5 µs. |
| R-2 | Over T1 and T2, the count of callbacks later than 10 µs is equal for option 0 and option 1 (±1 per 10 min). |
| R-3 | The SPI CSN trace shows the payload write of each flight frame within ±5 µs of the logging-off median. The calibration measured a launch at 175–189 µs after entry and lateness of 1–2 µs. |

### USB throughput

| ID | Criterion |
|---|---|
| U-1 | Sustained accepted rate ≥ 15 kB/s, about 1.5× the 9.8 kB/s full-reply stream, for 10 min with 0 drops. |
| U-2 | A 200 ms host pause gives 0 drops (budget about 260 ms). |
| U-3 | A 500 ms pause gives drops that are fully accounted for (U-4) and recovery to 0 queue depth within 1 s of resuming. |
| U-4 | Across every run, (sequence gaps) = (sum of LOG_OVERFLOW `a`) + (documented pre-capture discards). No unaccounted loss. |

### Capture completeness

| ID | Criterion |
|---|---|
| C-1 | Every capture starts with IDENT (with the RX re-select procedure for RX07/RX08). |
| C-2 | No invalid lines except a single stale prefix line straight after a reconnect, which is counted separately. |
| C-3 | A capture is called complete only when the last LOG_METRICS before the stop reports queue depth 0. |

### Confirmation transmission fidelity

| ID | Criterion |
|---|---|
| F-1 | For RX00 and RX01, the A1-phase SPI write sequence equals V13's slot for slot. The C3 STATUS reads are the only additions. |
| F-2 | A1 payload-write times sit on the 15,910 µs grid within ±2 µs of V13. |
| F-3 | Passive TX_DS shows 14/14 latched. If any A1 is not latched, the run cannot be used as a negative bind result. |
| F-4 | For RX03/RX04, the inter-A1 CONFIG (from the SPI trace) is 0x02 after the window, as in V13. RX09 shows 0x00. |
