# Hardware validation plan

Not authorised and not performed. No serial session, no flash, no RF.

USA-A stays conditional until one STM32F103 answers the flag question. A Blue Pill is enough. Do not use the RF module for this. The timer is the same block.

## Minimum experiment

TIM2, PSC = 35, ARR = 0xFFFF, channel 1 frozen output compare, `CC1IE` off, DWT `CYCCNT` running. USB serial for the results. Three tests, each a few lines:

**T1.** Read `CNT`, write `CCR1` equal to that read, then read `SR` after a few cycles and again after one full tick (36 cycles). Record `CC1IF`.

**T2.** Arrange `CNT == CCR1` (T1 will show whether that alone sets the flag). Clear with `SR = 0x1E5D` in the middle of that tick. Read `SR` before the counter leaves the value, and one tick later.

**T3.** Reproduce the stock order at a controlled phase: `CCR1 = CCR1 + P` with `P` chosen so the match falls 0, 1, 2, … CPU cycles after the store, then `SR = 0x1E5D`, then read `diff` and `SR`. The interesting points are "store when already equal" and "match during the `movw`".

| Observation | Edge model | Level model |
|---|---|---|
| T1 flag | stays 0 | becomes 1 |
| T2 flag after a mid-tick clear | stays 0 | returns to 1 before the tick ends |
| T3 losses | a few cycle-offsets around the stores | none |

One board, one afternoon, no radio. That is the whole silicon question for USA-A.

## What not to do

- Do not repeat P = 20 on an aircraft.
- Do not treat another HOPDIAG log as the silicon answer. Another 32.768 ms gap would still be a signature.
- Do not flash TFIX1 onto a module as a way of learning the flag. A module that stops showing gaps is consistent with the patch and also consistent with the level model, where the patch is a no-op for USA-A.

## If T1/T2 say edge

USA-A can be reported as a confirmed defect with a measured mechanism. Candidate A is then the patch to propose. Candidate B stays a separate, optional hardening: it is already model-independent, but it has no demonstrated stock overrun, so it does not belong in the same patch.

## If T1/T2 say level

USA-A is refuted for the STM32F103. The historical gaps need a different cause. USA-B and USA-C are unchanged, because they do not use the flag model. The AVR and XMEGA parts would still be unmeasured; their flag clear is a different peripheral.

## USA-B, only if someone wants it

A bench build that returns 20000 µs and burns 20100 µs in the callback, with a GPIO toggled at callback entry, would show a 32 ms extra gap on a logic analyser. That demonstrates the hole. It does not show that Hubsan or J6 Pro ever does it. It is not required to keep the verdict, which is already conditional on an overrun.
