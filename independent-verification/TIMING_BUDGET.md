# USB service timing budget (USBCTL1): what is known offline and what needs hardware

## 1. The governing constraint (SRC, CMP)

`loop()` in R2, USBCTL1 and TFIX1 (identical instruction sequence in R2 and USBCTL1):

```
while (CC1IF clear)
    if diff > 1800 ticks:                 // 0.9 ms
        Update_All()
        repeat up to 2: if diff > 3000 ticks (1.5 ms): p51_service()
```

**Each `p51_service()` call starts only with more than 1.5 ms left before the next RF callback.** Nothing checks the time after the call returns. So the condition for an unchanged RF schedule is:

> per-call wall time (code + USB copy + interrupt preemption during the call) < 1.5 ms

The cost of `Update_All()` (serial frame parsing) is the same in all three images. The 500 µs figure in R2's source comment is a design target with about 3× margin, not the limit.

A call that overruns does not lose a compare. CC1IF is set by hardware while the call runs, so the callback is late, not lost. That holds even in R2: the race needs the compare update itself to straddle the match. Overruns do, however, shift callback lateness, and in R2 and USBCTL1 the lateness distribution sets how often the race window is hit (IV-F008: events follow a specific lateness).

## 2. Offline numbers (EMU, exact instruction counts on the emulated paths)

| Path | Instructions per call |
|---|---|
| R2 logging, worst drain call | 4,396 |
| USBCTL1 idle overhead | +70 (median 164 vs 94) |
| USBCTL1 STATUS reply (worst seen) | 8,715 |
| USBCTL1 CAPS | 6,737 |
| USBCTL1 over-long line | 5,763 |

Since f411a7d a service call that formats a reply skips the logger, so formatting a reply and formatting a log line never add up in one call.

## 3. Converting to time: assumptions and range

| Term | Optimistic | Pessimistic | Basis |
|---|---|---|---|
| CPI on STM32F103 at 72 MHz (2 flash wait states, prefetch) | 1.0 | 4.0 | Flash waits on taken branches, literal loads and `snprintf` table walks. Not measured |
| STATUS code (8,715 instructions) | 121 µs | 484 µs | |
| `usb_cdcacm_tx` copy of ≤ 64 bytes into packet memory (stubbed in emulation) | 5 µs | 60 µs | INF |
| Interrupt preemption during the call (USART RX ≈ 26 bytes / 7 ms at 100 kbaud; USB endpoint interrupts) | 0 | 50 µs | INF |
| **Total** | **≈ 130 µs** | **≈ 600 µs** | |

- The "430 µs" of `FIRST_HARDWARE_TEST.md` is linear scaling by R2's measured 215 µs per 4,396 instructions. That figure falls inside this range.
- The hardware path that produced R2's 215 µs maximum was never identified. It may include a USB copy and preemption that do not scale with instruction count. So 430 µs is an estimate, not a bound.
- **Even the pessimistic 600 µs is 2.5× inside the 1.5 ms guard.** Offline evidence therefore does not show a timing risk. It cannot exclude one either: interrupt preemption and real CPI are unknown.

## 4. Identical callback code does not mean identical scheduling

- RF callback code is identical (IV binary comparison, CMP), but runtime scheduling can still differ through:
  - flash addresses changed for most functions, so prefetch alignment differs (cycle-level effect on callback duration, INF);
  - the amount of idle work and its preemption pattern.
- These can change the callback lateness distribution, and so the frequency of the lost-compare race in USBCTL1, which keeps the race. They cannot add a lost compare except through the race itself.

## 5. Questions by where they can be answered

| Question | Offline | Hardware needed |
|---|---|---|
| Is control code ever on the RF callback path? | Answered: no (CMP reachability) | – |
| Instruction count per path | Answered (EMU) | – |
| Wall time per call, including preemption | Range only | **Yes**: `LOG_TIMING service_max_us` already measures wall time with TCNT1 around the whole call |
| Worst case under load (logging backlog + STATUS stream + bind phase) | No | **Yes**: E-4 stress run |
| Callback lateness distribution change | No | **Yes**: `late_max_us` and `late25/late100` counts, R2 vs USBCTL1 |
| Race frequency in USBCTL1 vs R2 | No (model-dependent) | **Yes**: E-5 (RF receive-only gap count) |

## 6. Hardware acceptance criteria (proposed)

- `service_max_us` < 1,000 µs in every LOG_TIMING report during E-4 (stress), and < 500 µs at the 99th percentile (`service_p99_us`).
- `late100` count per minute no higher than R2's in the same configuration, judged by a Poisson comparison at 95%.
- Any `service_max_us` ≥ 1,500 µs is a failure: the guard has been exceeded.
