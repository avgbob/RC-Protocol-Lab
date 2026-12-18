# Scheduler investigation: 32.77 ms timer-wrap stalls at P = 20 µs

Status: **observed once, preserved, not deliberately repeated.** The mechanism is inferred from upstream code plus an exact timing signature; it has not been confirmed on hardware by a dedicated test.

## Observation (E03-polling-vs-rx, run id 33, 2026-12-14 20:14:28–20:14:52 UTC)

**Reproduction conditions (exact):**
- Firmware: `f35cal 3`, driver `current`, source `36d77b8`, XN297 driver `3538f18`, build Dec 14 2026 14:45:56. COM4 bench; aircraft bound and replying on channel 30.
- Command: `S W=125 P=20 D=600 R=700`, then `M 4000`, through the bridge request `E03-polling-vs-rx` (seed 33, sixth run).
- Previous run: baseline W125/P95, which ended at 20:14:27.

**Evidence:**

| Item | Value |
|---|---|
| SEND period | min 3,966 µs, **max 36,742 µs**; 243 periods off by more than 50 µs |
| Excess per event | 36,742 − 3,970 = **32,772 µs**, which is one full 16-bit wrap of TIMER2 (65,536 ticks × 0.5 µs = 32,768 µs) plus about 4 µs |
| Completion detection | min 497 µs, **max 33,281 µs** (= about 509 + 32,772), mean 2,494 µs. The stall happened inside the poll sequence |
| Run duration | 23.7 s for 4,000 slots (normally 15.9 s). The 7.8 s excess equals 243 × 32.77 ms (7.96 s) |
| Poll callbacks | 78,183; lateness mean 18 µs, max 64 µs; 31,193 more than 20 µs late. Stall rate ≈ 243 / 78,183 = **0.31 % of poll callbacks** |
| SEND lateness | max 5 µs (unaffected: a stall delays the whole schedule; the SEND then runs on its new, wrapped deadline) |
| Console | slack_min 2,614 µs, slack_bad 0, no heartbeat or host-loss events. The console was not involved |
| Telemetry | replies spread over all four hop channels in pairs (15: 43/63, 45: 113/125, 30: 95/109, 61: 58/67) instead of positions 4–5 only. The next run (E04 reference, 20:14:54) was back on channel 30 |
| Safety | the bridge's scheduler check terminated the request, sent K and verified the defaults |

**Comparison (no stalls):** P=50 (12,000 slots), P=95 (more than 100,000 slots) and P=0 spin (48,000 slots) all kept the period within 3,970 ± 50 µs. The P=0 spin waits inside one callback and returns a long time; P=50 polls return comfortably more than their own execution time.

## Mechanism (upstream `Multiprotocol.ino`, main loop, STM32 branch)

```c
next_callback = remote_callback() << 1;
cli();
OCR1A += next_callback;                       // TIMER2->CCR1 (absolute deadline, 0.5 us ticks)
TIMER2_BASE->SR = 0x1E5F & ~TIMER_SR_CC1IF;   // clear compare flag
diff = OCR1A - TCNT1;                         // 16-bit
sei();
if ((diff & 0x8000) && !(next_callback & 0x8000))
    debugln("Short CB:%d", next_callback);    // deadline already passed: call immediately
else
    ... while ((TIMER2_BASE->SR & TIMER_SR_CC1IF) == 0) { ... }   // wait for the compare
```

- **diff < 0** (the deadline has passed): handled. The "Short CB" path calls immediately.
- **diff > 0**: the compare will fire later. Correct.
- **diff == 0**: not treated as passed, so the loop waits for CC1IF. When the counter already equals CCR1, the compare event either:
  - fired at the counter edge **before** the flag was cleared and was then cleared, or
  - does not re-fire for a CCR1 written equal to the running counter.

  Either way the next CC1IF comes only after a full wrap: **32,768 µs**. This matches the measured 32,772 µs.

**When it happens:** when the next deadline lands in the same 0.5 µs timer tick as the `diff` read. That requires the callback's return value to be about equal to the time already spent past the previous deadline. In practice this means:
- a callback that returns about its own execution time; or
- a callback already running late by about its return value.

At P=20 the poll callback (about 20–23 µs of work including the calibration hooks) returns 20 µs. Deadlines therefore hover within a few µs of "now", and the exact-tick coincidence occurred in 0.3 % of polls.

## Instrumentation or a general upstream race?

- **The race itself is in upstream code** (`Multiprotocol.ino`, unchanged by the calibration build). Any protocol that returns a delay close to its own execution time, or that is late by about its return value, is exposed. The cost is a 32.8 ms gap in transmission (about 8 lost frames at the F35 period).
- **The instrumentation made it reachable here.** The calibration hooks (lateness measurement, check counting) add a few µs per poll. The firmware bounds allowed P=20, which is shorter than the instrumented poll callback.
- **Production F35 (LQ experimental / U4 baseline):** the first poll at 125 µs is always about 64 µs in the past when SEND returns (SEND takes about 190 µs). It takes the "Short CB" path with diff ≈ −128 ticks, far from 0. Subsequent 95 µs polls are well ahead. **No exposure observed** in more than 100,000 baseline slots.
- **Robustness consideration:** the production design deliberately returns a deadline that is already past (125 µs after a 190 µs SEND). If SEND execution time ever drifted to about 125 µs (different compiler, SPI clock or code path), the first poll could approach diff == 0. A first wait of W ≥ 505 (or W520) puts the deadline about 300 µs ahead of SEND's end and removes this exposure entirely.

## Not done (deliberately)

- No repeat of P=20 or any P < 50.
- **Non-hazardous confirmation options for the upstream discussion:**
  1. **Host model:** the PC test harness can model the loop with exact TIM2 semantics (CNT, CCR1, CC1IF, clear-then-read order) and replay measured callback durations. It would predict the stall rate against P without touching hardware.
  2. **Bench firmware (only if approved):** log `diff` at the wait entry. Any diff == 0 followed by a period over 30 ms confirms the mechanism directly.
- **Candidate upstream fix (for discussion with Pascal):** treat `diff == 0` (or diff below a few ticks) as already due:
  ```c
  if ((int16_t)diff <= 1 && !(next_callback & 0x8000))   // call immediately
  ```
  Equivalently, check CC1IF before clearing it, or clear the flag before writing CCR1.
