# USA-A: missed timer compare

**Verdict: CONFIRMED CONDITIONAL DEFECT.**

The condition is the compare-flag model. Under counter-edge semantics the stock sequence loses a full revolution. Under a level model that reasserts the flag while `CNT == CCR`, it does not. Both are implemented in `repro/scheduler_host.c` and both pass the same regression (see `REGRESSION_RESULTS.md`). RM0008 does not say which model the STM32F103 uses. See `TIMER_SEMANTICS.md`.

## The instruction sequence

Compiled form, HOPDIAG 3.3 USB, `loop` at `0x0800c14c`, critical section at `0x0800c1a2`. The same shape is in all 14 images (`logs/image_sequences.json`).

```
cpsid i
mov.w r3, #0x40000000      ; TIM2
ldr   r2, [r3, #0x34]      ; CCR1
add   r2, <next_callback>
str   r2, [r3, #0x34]      ; publish the new deadline
movw  r2, #0x1e5d          ; one instruction, the whole window
str   r2, [r3, #0x10]      ; clear CC1IF
ldr   r4, [r3, #0x34]
ldr   r3, [r3, #0x24]      ; CNT
subs  r4, r4, r3
uxth  r4, r4               ; diff
cpsie i
lsls  <tmp>, r4, #16
bpl   not_negative
tst   <period>, #0x8000    ; or lsls period,#16 / bpl on R2
beq   short_callback       ; already due
not_negative:
    ; wait while CC1IF == 0
```

There is no `cmp diff, #0` on that path in any of the 14 images. `diff == 0` falls into the wait.

The window between the `CCR1` store and the `SR` store is the `movw`. At PSC = 35 a timer tick is 36 CPU cycles, so the window is a small fraction of one tick. The equality case does not need the window at all: if `CNT` already equals the new `CCR1` when the flag is cleared, edge semantics never generate a match for that value.

## Preconditions (edge model)

Let the callback start on the tick where `CNT` becomes the old compare (that is why the flag was set). Let the returned period be `P` ticks, `P < 32768`, and let `W` be the ticks consumed before the `CCR1` store.

| `P - W` at the store | What happens |
|---|---|
| ≥ 2 | Deadline is at least two ticks ahead. The `movw` cannot reach it. Wait is exact. No loss |
| 1, and the tick edge falls inside the `movw` | Hardware sets `CC1IF` for the new match, the `str` clears it, `diff == 0`, the wait runs to the next revolution |
| 0 (`CNT` already equals the new compare) | The match edge happened while `CCR1` was still the old value, so it was not this deadline. The clear removes the old flag. `diff == 0`. Same one-revolution wait |
| < 0 and the overrun is < 32768 ticks | `diff` has bit 15 set, the period does not, short path runs immediately. No extra revolution |

So the loss is not "any late callback". A late callback of tens or hundreds of microseconds takes the short path. The loss is the case where the deadline lands on the clear, within one 0.5 µs tick.

`diff == 0` is required for the silent wait. One tick past the deadline is `diff == 0xFFFF`, which the short path does catch.

## What the host model does with that

`scheduler_host` steps a 16-bit counter, 36 cycles per tick, and runs the stock order with a 2-cycle gap for the `movw`.

- Work equal to a 1000 µs period, edge: `lost`, `diff == 0`, interval = 2000 + 65536 ticks. One extra 32.768 ms.
- Same input, level: flag is set again by the clear, interval = 2000 ticks, not lost.
- Tick edge placed inside the 2-cycle gap, edge: lost. Level: not lost.
- Work 50 µs past a 4000 µs period: immediate path, interval equals the work, both models.
- Eight ordinary 4000 µs callbacks starting at count 65000: every interval is 8000 ticks, both models, stock and both candidates.

The 34/288 and 508/2604 figures from the earlier emulator are grid counts. They are not reproduced here and they are not rates. This model answers specific inputs.

## What would have to be true for this not to be a defect

Only the level model. If the peripheral reasserts `CC1IF` for the rest of a tick in which `CNT == CCR1`, the clear does not stick and `diff == 0` still sees the flag. The host model confirms that. It is not what the reference-manual sentence says, and it is not what the ST forum answers about a compare written behind the counter describe. It is still not a measurement on an STM32F103. Until that measurement, the verdict stays conditional.

## Relation to our firmware

The sequence is upstream. R2, V11REF and every preserved HOPDIAG image contain it. TFIX1 is the local reversal of the two stores plus `diff == 0`, and under the edge model it removes the loss without moving a normal 4000 µs callback. It does not answer the silicon question by itself.
