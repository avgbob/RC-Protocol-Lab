# Instrumented hardware timing procedure (service execution, interrupt overhead, deadline margin)

**Status:** specification for the development session, plus an operator procedure. Nothing here has been built or run.

## Why the existing records are not enough

- `LOG_TIMING service_max_us` is wall time per `p51_service()` call (TCNT1 before and after), so it includes interrupts. It cannot separate code from preemption.
- `late_max_us` cannot show a lost compare (Phase 5).
- Nothing records how much time remains before the deadline when a service call ends. That remaining time is the quantity that matters (TIMING_BUDGET.md §1).

## Instrumented variant `P51_TIMING_INSTR`

- One compile-time option, applied **identically** to R2, USBCTL1 (corrected) and TFIX1, so the three builds stay comparable.
- With the option off, each image must stay byte-identical, as for the other options.

| Quantity | How | Record |
|---|---|---|
| Service wall cycles | DWT CYCCNT at entry and exit of `p51_service()` | histogram (8 bins) + max per second |
| Service cycles excluding interrupts | A cycle accumulator updated at entry/exit of the USB LP and USART IRQ handlers (`-Wl,--wrap` on the core handlers; core objects unchanged). The ISR time that falls inside a service call is subtracted | max per second |
| ISR overhead per second | Same accumulator, totals and maximum per ISR invocation | per second |
| Deadline margin after service | `(int16)(OCR1A − TCNT1)` immediately after each service call | minimum per second; count of calls ending with < 200 ticks (100 µs) left |
| Callback lateness | Existing `p51_note_callback` | unchanged |
| Lost-compare detector | At callback start, `micros()` since the previous callback vs the returned period. A gap exceeding period + 30 ms is counted, with the CNT/CCR1 values logged | count + first 4 events |

**Perturbation:** each probe costs a few cycles. Its cost is measured in a dry loop and reported in the first record.

**Option B (no firmware change):** a logic analyser on two spare GPIOs, toggled around the service routine and the callback. This needs the same small code addition, so it is no cheaper. Use it only if the DWT approach is rejected.

## Operator procedure (aircraft off, one image per session)

**Load cases, each 10 minutes, same model settings:**
- **L0** idle;
- **L1** logging backlog: bind loop, aircraft off;
- **L2** L1 plus a host STATUS stream every 50 ms (USBCTL1 only; for R2 and TFIX1 the STATUS stream is replaced by an equal-rate PING to a non-control image, which is harmless and ignored);
- **L3** L1 with the radio's serial frames at the normal 7 ms rate (Phase 5 shows that the events phase-lock to them).

**Acceptance per image and load:**
- service wall maximum < 1,500 µs;
- p99 < 500 µs;
- deadline margin minimum > 0, with no call ending under 100 µs;
- ISR overhead reported;
- the lost-compare detector: R2 and USBCTL1 may show events; TFIX1 must show 0 over a duration in which R2 shows ≥ 10 (Poisson design, EXPERIMENT_RECOMMENDATIONS E-5).

**Comparison:** USBCTL1 minus R2 under L0 to L3 isolates the control overhead. TFIX1 minus R2 isolates the scheduler change. All four instrumented builds share the probe cost.
