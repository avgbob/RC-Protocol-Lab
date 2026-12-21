# Timer semantics

Three layers. They are not the same evidence.

## Documented (RM0008, general-purpose timers)

`TIMx_SR.CC1IF`, channel configured as output: the flag is set by hardware when the counter matches the compare value (centre-aligned mode has a separate exception). It is cleared by software. The reset value of the bit is described as "the contents of `TIMx_CNT` match `TIMx_CCR1`". A later sentence, absent from early revisions of the manual, says that if `CCR1` is greater than `ARR`, `CC1IF` goes high on the overflow. Upstream sets `ARR = 0xFFFF` and does not use a compare above `ARR`, so that sentence is not the race.

`CC1IF` is rc_w0. Writing 0 clears it. Writing 1 leaves it. `0x1E5D` writes 0 only in bit 1.

Output-compare mode text: on a match the timer sets the flag, and the pin action depends on `OCxM`. Frozen mode (`OCxM = 000`, the usual setting for a software time base) does not move the pin and still sets the flag. libmaple's `TIMER_OUTPUT_COMPARE` is that mode; this audit did not re-vendor libmaple. The firmware calls `HWTimer2.setMode(TIMER_CH1, TIMER_OUTPUT_COMPARE)` and never sets `OC1PE`. There is no preload. The `CCR1` store is the live compare.

PWM mode is a different thing: the **pin** is a level compare (`CNT` vs `CCR`). The **flag** is still described as set when the counter matches. The pin level must not be used as a description of `CC1IF`.

The manual does not say:

- whether a flag cleared during the matching tick is set again before the counter leaves that value;
- whether writing `CCR1` equal to the current `CNT` sets the flag without a further counter clock.

Those two sentences are the whole of USA-A's open question.

## Inferred, not measured here

From the way the block is built (a compare sampled on the counter clock) and from ST forum answers on the same text:

- A compare written strictly behind `CNT` does not set the flag until the counter reaches that value after the wrap. That is the edge model. It is a forum answer (waclawek.jan, 2021, on an H7 question that quotes the same "matches" sentence), not an F103 erratum and not a bench result from this audit.
- A read-modify-write of `SR` can clear a flag that sets in the same window. Upstream does not do that. It writes a constant.

The two models in `scheduler_host`:

| Model | Rule used | USA-A on the stock sequence |
|---|---|---|
| EDGE | `CC1IF` sets only on the tick where `CNT` increments onto `CCR` | loss when the deadline is on the clear |
| LEVEL | `CC1IF` is forced set on any cycle with `CNT == CCR`, including immediately after a clear or a `CCR` write | no loss |

EDGE is the better reading of the manual plus the forum answers. LEVEL is the reading that makes "matches" a level for the whole tick. Neither has been checked on an STM32F103 in this work.

## Not verified

No logic analyser, no debugger, no scope, no `silicon-probe` run. The historical 32.768 ms gaps are consistent with EDGE and do not measure `CC1IF`. See `HISTORICAL_HARDWARE_EVIDENCE.md` and `HARDWARE_VALIDATION_PLAN.md`.

## Emulator fidelity

The earlier independent emulator (`iv_timer_models.py`) runs real R2/TFIX machine code under Unicorn and applies EDGE or LEVEL at memory hooks. This audit did not re-run it (unicorn is not installed here) and does not adopt its 34/288 grid. `scheduler_host` is a separate model of the source order, with an explicit 2-cycle gap where the binaries have one `movw`. It is not a cycle-accurate pipeline model and it does not claim CPI on the STM32 flash wait states. It is enough to show the branch taken for each input, which is what the verdict uses.

The compiled binaries are the instruction-order evidence. The host model is the consequence evidence. The chip is still unmeasured.
