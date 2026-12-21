# Timing and resources (offline)

**Every time below is an estimate from emulated instruction counts. The 500 µs criterion is not physically validated.**

| Source | Max instructions per `p51_service()` call | Includes the USB driver? | At 72 MHz, CPI 1–2 |
|---|---:|---|---|
| Reviewer `adv_cost.py`, reproduced exactly | 10,123 | No | 141–281 µs |
| Author's matrix | 10,556 | No | 147–293 µs |
| This review, real driver code | **14,023** | Yes | **195–389 µs** |

- **Method gap (RA-04).** Stubs make `usb_cdcacm_tx/rx` free. Their byte-by-byte copies are part of the real call.
- **CPI is an assumption.** Two flash wait states, bus contention and interrupts can raise it. At 14,023 instructions, the 500 µs limit allows an average CPI of 2.57.
- **Guard.** `loop()` starts a call only with at least 1,500 µs left, so the estimate leaves about 1,100 µs before the RF deadline. The guard is unchanged.
- **Stack.** 912 bytes maximum in main-loop context. Nested interrupts are extra.
- **RAM.** `.data` + `.bss` = 8,552 of 20,480 bytes.
- **Queue.** 384 bytes; input is not read unless 176 are free. It never overflowed, and 60 of 60 replies arrived in order after saturation.
- **Starvation.** Each call is bounded: 64 bytes read, one line, one 64-byte chunk sent. No unbounded loop was found.
- **Interrupts.** The generation and stale counters are read with interrupts masked. The transmit ring is not protected against a reset (RA-01 c).

## What hardware must measure

1. Longest `p51_service()` wall time, interrupts included, while STATUS is retransmitted and a connection boundary occurs under bind load.
2. Smallest time left before the RF callback when a call returns.
3. RF callback lateness with control idle, and with control loaded, against R2.
4. Unused stack after the session.
