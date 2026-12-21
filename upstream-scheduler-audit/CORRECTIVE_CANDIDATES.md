# Corrective candidates

Two separate patches. Neither is applied to upstream, to the F-35 / P51 / USB trees, or to a module. Both are in `repro/scheduler_host.c` as `POL_TFIX` and `POL_ELAPSED`.

## A — missed compare (TFIX1, already built locally)

```c
cli();
#ifndef STM32_BOARD
    TIFR1 = OCF1A_bm;
#else
    TIMER2_BASE->SR = 0x1E5F & ~TIMER_SR_CC1IF;
#endif
OCR1A += next_callback;
diff = OCR1A - TCNT1;
sei();
if (((diff & 0x8000) && !(next_callback & 0x8000)) || diff == 0)
    /* already due */
```

Clear the old flag before the compare is published, and treat `diff == 0` as due. `diff == 0` has to stay outside the period guard: a long period that lands exactly on the counter is due, not a 32 ms wait.

The lab TFIX1 ELF already has this order (`movw` / `str SR` / `ldr CCR` / `add` / `str CCR`) and the `cmp r4,#0; beq` at `0x08007070`. This audit did not rebuild it. The host model is the regression. Under EDGE it removes both the equality loss and the straddle loss. Under LEVEL the stock code already did not lose them, and TFIX1 still keeps normal intervals.

It does not fix USA-B. An overrun of 200 ticks on a 40000-tick period still waits a revolution.

It does not fix USA-C.

## B — long-period overrun (not the same patch)

Keep the guard. Add an unsigned elapsed test taken **before** the compare is moved:

```c
uint16_t old = OCR1A;
uint16_t elapsed = (uint16_t)(TCNT1 - old);   /* ticks since the deadline that fired */
/* then the TFIX1 clear-before-add, and: */
int overrun = next_callback != 0 && elapsed >= next_callback;
if (overrun || diff == 0 || ((diff & 0x8000) && !(next_callback & 0x8000)))
    /* already due */
```

`elapsed` is valid while the callback itself is shorter than one revolution (32.768 ms). A callback longer than that wraps `elapsed` and can look short. That assumption is stated because a pathological stuck callback can exceed it. The host model passes:

- 20000 µs period, 500 µs of work: still waits, interval 40000 ticks. The guard is doing its job.
- 20000 µs period, 20100 µs of work: immediate, interval 40200 ticks, both flag models. Stock and TFIX1 lose the revolution on this input.

This candidate was not compiled with an arm toolchain and was not linked into MultiProtocol. It is a host-model candidate only.

## What neither patch changes

- The bytes of a protocol packet.
- The meaning of a normal period below 16.384 ms.
- Wrap of a healthy 4000 µs stream across `CNT = 65535`.
- The decision to keep the `0x8000` guard for a long remainder that is still in the future.

## USA-C

Not patched here. The smallest fix is to reject or saturate a return ≥ 32768 µs, or to schedule it in more than one 16-bit step (the pre-2019 loop already chopped long waits into 500 µs pieces). That is a third change and should not be mixed into A or B. FrSky V's bind constant and the IKEA constant need a protocol-level look before anyone "corrects" them into a 65 ms gap the receivers may never have seen.
