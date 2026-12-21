# TIMER2 CC1IF semantics: documentation, implementation evidence, models

Four kinds of evidence are kept apart in this audit:

| Label | Meaning |
|---|---|
| **DOC** | ST documentation |
| **COMMUNITY** | Practitioner reports (not authoritative) |
| **HW-HIST** | Our own historical hardware data |
| **MODEL** | Our emulators |

**Nothing below is confirmed silicon behaviour for the exact case that matters.**

## 1. What the documentation states (DOC)

- **Flag definition.** The CC1IF description, quoted on ST's forum from the reference manual, says: for an output channel, the flag is set by hardware when the counter matches the compare value (with exceptions in centre-aligned mode), and it is cleared by software.
- **Status values.** Value 1 is defined as: the content of TIMx_CNT matches the content of TIMx_CCR1.
- **CCR above ARR.** A later manual for a related part adds that when CCR1 exceeds ARR, CC1IF goes high on the counter overflow.
- **What is not stated.** The documents do not say whether "matches" means:
  - a single event at the counter transition (EDGE); or
  - a condition that can re-assert the flag during the matching tick after software clears it, or when CCR1 is written equal to CNT (LEVEL).

  The prescaler (PSC = 35, so one CNT value lasts 36 CPU cycles) makes the distinction material.

## 2. Implementation evidence from practitioners (COMMUNITY: indicative only)

- **Late CCR.** A long-standing ST forum expert answers that if CCR is set below CNT, the compare interrupt does not occur until the counter reaches CCR again after wraparound. This is consistent with an event at the transition, not a level comparison.
- **ARR edge cases.** The same expert notes, for ARR, that the timer's behaviour at such edges is partly undocumented, and that the update happens on the clock that rolls over the prescaler. This means events are tied to counter clock edges. It concerns ARR, not CCR1.
- **Missing flags.** A user reports cases where the counter matches CCRx but CCxIF is never seen, occurring while the timer's ISR handled a previous flag. Their suspicion was flag clearing by the SR write.
- **Read-modify-write loss.** ST community answers also describe the classic loss when a flag set between reading and writing SR is cleared by a read-modify-write.
  - **R2 does not do this:** it writes the constant `0x1E5D`, which clears only CC1IF (rc_w0).
  - So R2's loss can only be the order (CCR1 store before SR clear), not read-modify-write.

## 3. Our hardware evidence (HW-HIST): consistent with EDGE, not proof of it

- **R2 (Phase 5).** 152 one-revolution delays, phase-locked to MULTI serial frames.
  - Under the LEVEL model, R2's compiled `loop()` loses **no** compare (MODEL, IV-F006).
  - So either EDGE-like semantics hold, or another mechanism produces the delays.
- **HOPDIAG 3.3.** 4 events.
  - No catch-up afterwards, which matches 16-bit wrap arithmetic.
  - Each follows a SEND that was +324 to +327 µs late.
  - Statistics are in FINDINGS_REGISTER IV-F008, revised.
- **What neither shows.** Neither distinguishes "flag cleared after a match in the update window" from "a stall long enough to defeat the 16-bit late check".

## 4. Models (MODEL)

| Model | R2 / USBCTL1 compiled `loop()` | TFIX1 |
|---|---|---|
| EDGE, 1 cycle per instruction (original emulator) | 34/288 lost | 0 |
| EDGE, weighted cycles (independent emulator) | 32/288 lost | 0 |
| LEVEL (both cost models) | 0 lost | 0 |

**TFIX1 is correct under both semantics.** Under EDGE it removes a real race. Under LEVEL it is equivalent to R2. That is why TFIX1 can be evaluated on hardware without first settling the semantics. The hardware question is only whether the 32.768 ms events disappear.

## 5. How to obtain confirmed silicon behaviour (no RF needed)

`silicon-probe/timer_cc1if_probe.ino`:
- **T1:** writes CCR1 equal to CNT.
- **T2:** clears CC1IF during the matching tick.
- **T3:** R2's store order with the match placed at controlled CPU-cycle offsets.

It uses DWT CYCCNT and USB serial only, and runs on any STM32F103 board. A Blue Pill avoids reflashing the RF module. It has not been built or run.

| Result | Expected under EDGE | Expected under LEVEL |
|---|---|---|
| T1, T2 flags | 0 | 1 |
| T3 | Losses in a window of a few cycles around the stores | None |

This is the cheapest experiment that turns MODEL into silicon evidence.
