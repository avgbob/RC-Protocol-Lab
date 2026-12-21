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

## C — long intervals without moving the three wrapped protocols

Do not put the pre-2019 0.5 ms chunk loop back as the only path, and do not change `remote_callback() << 1` to a wider type by itself. Both honour FrSky V 53460 µs, Ansluta 65535 µs and NanoRF 40000 µs, which is an air-time change. See `USA-C_PROVENANCE.md`.

Keep the `uint16_t` line as the default. Add an opt-in that is 0/NULL today:

```c
static uint32_t schedule_us_override; /* protocol sets; loop consumes and clears */

uint16_t legacy = (uint16_t)(remote_callback() << 1);
if (schedule_us_override) {
    uint32_t us = schedule_us_override;
    schedule_us_override = 0;
    /* wait `us` in 0.5 ms chunks, or as a 32-bit tick count.
       Do not use this unless the protocol set the override. */
} else {
    OCR1A += legacy; /* today's behaviour, including the three wraps */
}
```

Opting FrSky V, Ansluta or NanoRF in is a protocol change with its own compatibility note. The scheduler patch alone must leave them wrapped.

## D — enhanced payload longer than requested

Not applied. In `XN297_ReadEnhancedPayload`, after the PCF length is decoded and before the payload loop:

```c
if (pcf_size > 32 || pcf_size > len)
    return 255;
```

This is what HOPDIAG `F35_hd_read` already does for a hardcoded length of 1. It makes the harness's 2-byte reply to a 1-byte request return 255 at every optimisation level, and it does not change a call whose PCF length equals `len`. Index check: `repro/usa_d_bound.c`.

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

Not patched in firmware. Section C above is the compatible shape: keep the truncating default, add an opt-in. Restoring the pre-2019 500 µs loop as the only scheduler would change FrSky V bind, Ansluta and NanoRF. FrSky V's literal was on the air before 1.3.0.43 and is still what Deviation sends. Ansluta's 65 ms and NanoRF's 40 ms were never scheduled by a MULTI release. Those are protocol decisions, not a scheduler cleanup.
