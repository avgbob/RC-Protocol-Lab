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

The opt-in wait is not a drop-in of the 2016 chunk loop. That loop called `Update_All` every 0.5 ms and aborted the gap on a protocol change. HEAD polls `Update_All` while more than ~900 µs remain and lets the armed compare finish. A restored loop would also reopen USA-A once per chunk. Whichever wait the opt-in uses has to keep a service call, and the patch has to say whether a protocol change aborts the remainder. `USA-C_CHUNKED_INTERACTION.md`.

## D — enhanced payload longer than requested

> **Superseded fix (2026-12-21):** the candidate described here, which rejects `pcf_size > len` before the payload loop, is replaced by `repro/usa_d_patch/xn297-enhanced-rx-length.patch`. The old one left the previous packet's bytes in `packet_in`, so OMP's voltage salvage could read a stale value when only the length field was corrupted. The new patch stores the first `len` bytes, then returns 255. See `USA-D_UPSTREAM_REPORT.md`.

Not applied. Tested in `repro/usa_d_xn297.c` as `XN297_ReadEnhancedPayload_cand`.

Do not hardcode `pcf_size > 1`. That is HOPDIAG `F35_hd_read`, and it rejects SGF22's 3-byte telemetry. Do not require `pcf_size == len`. REALACC and XERALL depend on a shorter success, including XERALL's empty payload.

```c
uint8_t cap = len;
if (xn297_crc && cap > 28)
    cap = 28;                 /* len+4 must fit in buffer[32]; no caller is this large */
else if (!xn297_crc && cap > 30)
    cap = 30;
XN297_ReceivePayload(buffer, cap + 2);
/* ... decode pcf_size from buffer[0] ... */
if (cap != len || pcf_size > 32 || pcf_size > len)
    return 255;
/* existing loop and CRC, unchanged. A fitting CRC failure still stores msg[] then returns 255. */
```

A fitting packet, including PCF 0 and PCF < `len`, runs the current body. Suite: `logs/usa_d_xn297.txt`, `failures 0`. Compatibility: `USA-D_COMPATIBILITY.md`.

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

Not patched in firmware. Section C above is the compatible shape: keep the truncating default, add an opt-in. Restoring the pre-2019 500 µs loop as the only scheduler would change FrSky V bind, Ansluta and NanoRF, and it would also change input servicing and protocol-switch latency (`USA-C_CHUNKED_INTERACTION.md`). FrSky V's literal was on the air before 1.3.0.43 and is still what Deviation sends. Ansluta's 65 ms and NanoRF's 40 ms were never scheduled by a MULTI release. Those are protocol decisions, not a scheduler cleanup.
