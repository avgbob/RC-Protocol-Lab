# USA-B: long callback periods

**Verdict: CONFIRMED CONDITIONAL DEFECT.**

The condition is an overrun of a scheduled period of at least 32768 ticks (16.384 ms). The guard itself is intentional and is the right test for a deadline that has not been missed. TFIX1 does not change it.

## Why the term is there

Before `9b499ab7` (2019-10-31) the loop was effectively "if `diff` has bit 15 set, the callback is already due, run it again". A period of 40000 ticks (20 ms) leaves a remainder of 39000 ticks after a 1000-tick callback. 39000 has bit 15 set, and the callback is **not** late. The naive test would spin the protocol. `!(next_callback & 0x8000)` refuses to treat a high `diff` as lateness when the period itself lives in the top half of the 16-bit range. That is modular-arithmetic protection, not an accident. `scheduler_host` checks the two predicates directly: stock does not call that 19.5 ms remainder late; the naive test does.

## The hole

The same bit cannot also mean "overrun". If the callback runs for 40200 ticks and the period is 40000:

- The new compare is 200 ticks behind `CNT`.
- The match edge of that compare happened while `CCR1` was still the old value, so neither the edge model nor the level model sets the flag for it. After the update, `CNT != CCR`, so a level reassert does not heal it.
- `diff` is 65336, bit 15 set. The period's bit 15 is also set, so the short path is not taken.
- The wait runs until the counter comes around: 65336 ticks. The interval is `40200 + 65336 = 105536` ticks, which is the period plus one revolution.

This is the host-model result for both semantics, for stock and for TFIX1. The level/edge question that conditions USA-A does not condition USA-B.

A period below 32768 ticks does not have this hole. An overrun of a 4000 µs callback sets bit 15 of `diff` and not of the period, and the short path runs at once. That case passed.

## Is it reachable on a supported protocol?

The scheduler will accept these returns (ticks = `(uint16_t)(us << 1)`). Anything with bit 15 of the tick count set disables late detection. Rows are from `logs/long_returns.json`, upstream HEAD, return statements ≥ 15000 µs.

| Protocol callback | Return (µs) | Scheduled (µs) | Late detect | Notes |
|---|---:|---:|---|---|
| DSM RX | 15000 | 15000 | on | under the threshold |
| Hubsan | 15000 | 15000 | on | |
| V761 | 15730 | 15730 | on | |
| FrSky RX | 18000 | 18000 | off | three sites |
| MLink | 18136 | 18136 | off | |
| SLT | 19000 | 19000 | off | |
| LOLI | 20000 | 20000 | off | |
| ASSAN | 22520 | 22520 | off | |
| Height | 22700 | 22700 | off | |
| MLink | 22720 | 22720 | off | two sites |
| Corona | 26791 | 26791 | off | |
| Hubsan | 28000 | 28000 | off | |
| MLink | 28712 | 28712 | off | bind confirm comment |
| ESky150 v2 | 30000 | 30000 | off | bind period |
| J6 Pro | 30000 | 30000 | off | |
| FrSky V | 53460 | **20692** | off | bind only; see USA-C |
| IKEA Ansluta | 65535 | **32767** | off | every call; see USA-C |

Disabling late detection is not a failure. A failure needs the call that returned that period to run longer than the period. The returns above are the delay until the next call, after a packet has been built and started. Nothing in this audit shows one of those bodies blocking for 16 ms or more. A stuck SPI transaction could, and that would be a second fault. HOPDIAG's frozen gaps were cited previously as "reachable in principle". The 3.3 events are not that case: the long tours sit on a ~31.76 ms tour, which is eight short slots, not one 30 ms callback (see the hardware note).

So: the hole is real, semantic-independent, and present whenever a ≥ 16.384 ms callback overruns. No supported protocol has been shown to enter it. That is the condition in the verdict. It is not a reason to delete the guard.

## TFIX1

TFIX1's extra test is `diff == 0`, compiled as `cmp r4, #0; beq short_path` at the target of the sign test (`0x08007070` in the lab ELF). An overrun by 200 ticks produces `diff == 65336`, not 0, and the period's high bit still suppresses the short path. The host model loses the revolution with TFIX1. The guard is unchanged on purpose in that patch, and this audit agrees the guard must stay for the non-overrun case.
