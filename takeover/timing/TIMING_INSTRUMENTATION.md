# Instrumented timing builds: R2-TI, TFIX1-TI, USBCTL2-TI

Status: **built and verified offline; hardware-unvalidated; measurement only.**
Authorization (operator, 2026-12-21 11:06): instrumented timing builds are authorized.
Not authorized: flashing, hardware operation, RF transmission and aircraft testing.
These images are never candidates for anything. They exist to replace *assumed* timing bounds with *measured* ones
for the three uninstrumented images, which stay the subjects of acceptance.

## 1. Images

| Variant | Instrumented from | Image | SHA-256 | Bytes |
|---|---|---|---|---|
| `r2-ti` | R2 `e41004b8…52e4` | `P51_R2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin` | `20f286c9062d6b46bb418aa3704d5b833d6866f4074c8b5e5f1aad7a52fe80f9` | 63,708 |
| `tfix-ti` | TFIX1 `b3be0d35…f26b` | `P51_R2_TFIX1_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin` | `7a81a75e2d597a916eba26e99acbf7fb8b2278d01cf67e9c56dc03d3ff26c7d0` | 63,708 |
| `ctl-ti` | USBCTL2 `5a45c491…66e2` | `P51_R2_USBCTL2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin` | `3ab1641f99bcbfee22146f7d73ec077ef14c0c9793fdbeb208f9d63a93fa0fdd` | 68,564 |

Location: `hopdiag-usb-audit/fw/images/timing/<variant>/`, with `BENCH_PROVENANCE.json`, `firmware.map` and `firmware.elf.xz`.

Provenance:
- Source commit `884eee8`, clean tree.
- Pinned recipe: xPack GCC 8.3.1-1.4 and STM32F1 board package 1.3.1.
- `tests/test_release_images.py::TimingImages` rebuilds all three byte-identically.

USBCTL2 and TFIX1 stay separate, as instructed: `ctl-ti` contains no timer fix, and `tfix-ti` no control code.

**The references are preserved.** Each tree carries the hooks as `#ifdef P51_TIMING_INSTR`, or as macros that expand to nothing.
With the option off, `build_variants.py` rebuilds and **asserts** the reference images unchanged:

- R2 `e41004b8…`;
- TFIX1 `b3be0d35…`;
- USBCTL2 `5a45c491…`.

The two compiled-out variants (`ctl-off`, `tfix-off`) also equal R2.

## 2. What is measured

All probes only update RAM counters. There is no formatting, no USB and no waiting inside a probe.

The counters leave the module as five extra log records (`TI_*`), one per service call. They are emitted after
`LOG_TIMING` and `LOG_COUNTS` in the existing once-per-second report, i.e. from the main loop's guarded idle time,
like every other record. The window is frozen (snapshot, interrupts masked for about 15 words) at the same point where
`LOG_TIMING` samples and resets its own maxima. As a result:

- the TI window and the `LOG_TIMING` window are the same interval;
- windows are contiguous;
- nothing measured while the report is being emitted is lost.

| Record | Fields (a, b, c; raw) | Probe location |
|---|---|---|
| `TI_SVC` | wall max cycles, exclusive max cycles, service calls | `p51_service()` entry and exit (wraps `p51_ctrl_service()` + `p51_service_body()` on USBCTL2) |
| `TI_MARGIN` | min margin (TIMER2 ticks, signed); calls with < 100 µs left; calls with < 0 | `(int16)(OCR1A − TCNT1)` at `p51_service()` exit |
| `TI_ISR` | USART2 RX ISR cycles in window, max cycles, invocations | wrapper around the sketch's `__irq_usart2` (body renamed `p51ti_usart2_body`) |
| `TI_CB` | gaps ≥ 30 ms, max gap cycles, first long gap cycles; raw = TIMER2 CNT, CCR1 at that gap | `p51_note_callback()`, entry of every SGF22 RF callback |
| `TI_INFO` | probe overhead (cycles of a CYCCNT read pair), core clock 72,000,000, version 1 | measured once when the probes are enabled |

**Exclusive service time** is wall time minus USART2 ISR cycles inside that call. The other interrupts are not
subtracted: the libmaple USB low-priority ISR, SysTick, and the TIMER3 CC2 end-of-frame handler `ISR_COMPB`. So
exclusive time is an **upper bound** on the service code's own time, and the difference between wall and exclusive is
a **lower bound** on interrupt contribution.

**The lost-compare detector** counts RF-callback gaps of 30 ms or more:

- No SGF22/F35 period exceeds 15.91 ms.
- A lost TIMER2 compare adds a full timer revolution (32.768 ms).
- The first callback after an F35 experiment boundary is skipped (`p51_skip_late`, armed in `F35_init`), so a protocol
  re-init is not counted.

## 3. Resolution, wrap, uncertainty

| Quantity | Clock | Resolution | Wrap / range | Uncertainty and bias |
|---|---|---|---|---|
| Service wall / exclusive | DWT CYCCNT, 72 MHz | 13.9 ns | 32-bit, 59.65 s; intervals are unsigned differences far below that | Excludes the TCNT1 read and the probe call (a few instructions at each end); includes one CYCCNT read pair (`TI_INFO.a`). Error < 1 µs. |
| Callback margin | TIMER2 CNT/CCR1 | 0.5 µs | int16: ±16.38 ms | Sampled at the last probe in `p51_service()`; the ~20 instructions after it (histogram update, return to `loop()`) are not deducted, so margin is overstated by ≤ ~1 µs. A call running > 16.38 ms past its deadline would alias positive; such a call is visible as wall max > 16 ms in `TI_SVC`. Margin exists only for calls that ran: `loop()` starts a call only with > 1,500 µs left. |
| USART2 ISR | DWT | 13.9 ns | as above | Wrapper overhead (entry/exit, ~21 instructions) is not inside the measured interval. Share = ISR µs ÷ window span (`LOG_TIMING` tick difference, ±1 ms). |
| Callback gap | DWT | 13.9 ns | a gap > 59.65 s aliases (module idle that long) | Threshold 30 ms vs a nominal ≤ 15.91 ms and a lost-compare signature of +32.768 ms. Gap is measured at callback entry, so it includes loop-dispatch jitter (µs). |
| Window | `micros()` | 1 µs | — | One window ≈ 1 s; the first and last windows of a capture may be partial. |

**Cross-check between clocks.** `LOG_TIMING.service_max_us` (TIMER2, 0.5 µs ticks, truncated to µs) and
`TI_SVC` wall max (DWT) measure the same calls with independent clocks, and must agree within 3 µs per window
(stage check M5). A disagreement means a probe or clock assumption is wrong, and the capture is not used.

## 4. Overhead

Probe cost in the emulator, as instructions added per event (`results_overhead.json`); identical for the three images:

| Event | Reference | Instrumented | Added | Time at 72 MHz, CPI 1–2 | On the RF path? |
|---|---|---|---|---|---|
| Idle service call (no report) | 94 (USBCTL2: 181) | 139 (225) | 45 (44) | 0.6–1.25 µs | No: main-loop guarded time |
| RF callback entry (`p51_note_callback`) | 17 | 35 | 18 | 0.25–0.5 µs | **Yes**: delays every RF callback's radio actions by ≤ 0.5 µs |
| USART2 RX byte ISR (no-byte path) | 23 | 44 | 21 | 0.3–0.6 µs | Interrupt |
| Report | — | 5 extra records/s | — | one record per service call | No |

Static cost: +592 B `.text` (TFIX1-TI: +576 B, alignment) and +128 B `.bss`.

The RF-path perturbation (≤ 0.5 µs per callback) is two orders of magnitude below the lateness limits used in
validation: 65 µs under bind load and 10 µs idle. Flash wait states can make real CPI exceed 2. The hardware value is
reported directly by `TI_INFO.a` (cycles of one probe read pair).

## 5. Compiled-code differences (`compare_compiled.py`, `results_compiled_diff.json`)

Functions were compared by disassembly, with addresses, literal pools and alignment padding masked. The vector table
and the init array were compared as lists of target symbols. The result is the same for all three pairs:

- **Changed:** `p51_service()` (probes, report phases 4..8, snapshot), `p51_note_callback()` (gap probe) and
  `__irq_usart2` (now the wrapper).
- **Added:** `p51ti_usart2_body()` (the original handler, unchanged code) and `p51ti_window_reset()`.
- **Unchanged:** every other function, 440 in R2-TI/TFIX1-TI and 453 in USBCTL2-TI. This includes `loop()`,
  `SGF22_callback()`, `setup()`, `ISR_COMPB()`, `Update_All()`, `protocol_init()`, `update_serial_data()` and the radio code.
- **Tables:** vector table and init array have identical targets.

The comparator was checked against a real difference: R2 vs TFIX1 reports `loop()` changed (the TIMER2 fix) and nothing else.

## 6. Offline verification

`test_ti_emulated.py` runs the **compiled ELFs** in Unicorn, with CYCCNT modelled as executed instructions (CPI 1),
which checks wiring, arithmetic and window logic but not timing. It is all PASS on the three TI images, and on the
three references, which emit no TI record. It covers:

- report records;
- probe overhead;
- signed margin minimum, the < 100 µs and < 0 counts;
- the lost-compare gap (+32.768 ms) and the skipped post-init gap;
- ISR count and total;
- an ISR nested in a service call (wall includes it, exclusive excludes it);
- window reset;
- checksums;
- the validation tool's own analyser reading the firmware's output.

Mutation test (R2-TI rebuilt with each mutation):

| Mutation | Failing checks |
|---|---|
| no window reset at snapshot | 4 |
| ISR not counted | 2 |
| margin unsigned | 4 |
| long-gap threshold 60 ms | 4 |
| exclusive time not subtracting the ISR | 2 |
| margin threshold 50 µs | 2 |
| skip flag ignored | 3 |

One mutation, the int16 cast replaced by a uint16 cast into an int16 variable, is equivalent and was replaced by
"margin unsigned".

A design flaw was found and fixed during this work. The first version reset the TI window at the last report phase,
so measurements taken during the five report calls were lost, and the records were not one snapshot. The emulator
test exposed this, and the snapshot at `LOG_TIMING` replaced it.

Validation-tool self-test, `p51_validation.py --selftest --stage timing-all` (protocol model, synthetic TI records): PASS.
As a negative control, R2-rate lost compares injected into the TFIX1-TI stage fail check M8.

## 7. Hardware workflow (queued; requires authorization)

The capture is passive, and **nothing is written to the module**, including on USBCTL2-TI, where control stays idle
without a HELLO. Aircraft OFF throughout. The radio settings are those of the existing package: MULTI, SGF22, F35,
AETR, RX 00, Option 2.

Each stage takes about 2 minutes:

1. 60 s idle with External RF on.
2. 60 s with BIND held, identical to the R2 baseline capture.

There are two operator actions per stage. Each image needs its own flash.

Proposed single session, combined with the existing validation package to minimise flashes and handling:

| # | Flash | Run | Why |
|---|---|---|---|
| 1 | R2-TI | `Run-Validation.cmd -Stage TI-R2 -Port COMn` | Measured margin and service time for the reference; **positive control**: the detector must see R2's known lost compares (baseline 152/2829) |
| 2 | TFIX1-TI | `-Stage TI-TFIX1` | Measured timing with the fix; both detectors must show 0 |
| 3 | TFIX1 | `-Stage TFIX1` (existing T1–T7) | Acceptance evidence on the uninstrumented image |
| 4 | USBCTL2-TI | `-Stage TI-USBCTL2` | Measured margin/service with control compiled in (idle control) |
| 5 | USBCTL2 | `-Stage USBCTL1` (existing U checks) | Acceptance evidence; **still blocked** pending the separate reviewer (HARDWARE_READINESS.md) |
| 6 | your normal image | — | Restore |

Steps 1–3 do not depend on USBCTL2's independent review. If only partial authorization is given, the order still holds.

Stage checks (`p51_validation.py`):

| ID | Check | Criterion |
|---|---|---|
| M1 | instrumented image reporting | every window carries the five TI records (version 1, 72 MHz) |
| M2 | nothing answers as a control module | 0 Z lines |
| M3 | bind load present | ≥ 1,500 A0 intervals |
| M4 | probe overhead | ≤ 8 cycles |
| M5 | DWT vs TIMER2 service max | ≤ 3 µs every window |
| M6 | measured service wall time | < 1,500 µs guard (target ≤ 500) |
| M7 | measured margin at service exit | ≥ 500 µs, none negative |
| M8, R2-TI / USBCTL2-TI | gaps vs A0-interval method | gaps ≥ A0 one-period-late count, and > 0 when that count > 0 |
| M8, TFIX1-TI | lost compares | 0 and 0 |
| M9 | USART2 share and max | reported only |
| M10 | capture integrity | 0 bad lines, 0 dropped |

Do not analyse TI captures with the contributor kit's `diagnostic.py`: it does not know the `TI_*` records, and would
count them as invalid lines.

## 8. Reproduce

```sh
. tc/env.sh                                            # GCC_BIN, BOARD (pinned toolchain)
python3 takeover/timing/apply_timing_instr.py --check  # anchors present once; "already" when applied
python3 hopdiag-usb-audit/fw/build_variants.py --board $BOARD --gcc $GCC_BIN --out /tmp/ti            # references (asserted)
python3 hopdiag-usb-audit/fw/build_variants.py --board $BOARD --gcc $GCC_BIN --out /tmp/ti --only r2-ti tfix-ti ctl-ti
NM=$GCC_BIN/arm-none-eabi-nm
python3 takeover/timing/test_ti_emulated.py --dir /tmp/ti --nm $NM
python3 takeover/timing/compare_compiled.py --dir /tmp/ti --tc $GCC_BIN
python3 takeover/timing/measure_overhead.py --dir /tmp/ti --nm $NM
python3 hopdiag-usb-audit/host/p51_validation.py --selftest --stage timing-all --out /tmp/vt
```

## 9. Limits

- Emulation is not timing: every µs figure above is an estimate, until a hardware capture exists.
- Only the sketch's USART2 RX interrupt is separated. USB, SysTick and TIMER3 interrupt time stays inside the
  "exclusive" figure.
- The instrumented images differ from the subjects of acceptance (Section 5). Their measurements bound the references'
  timing: same code plus ≤ 45 instructions per service call. They do not replace acceptance testing of the uninstrumented images.

## 10. Validating the overhead on hardware, and the command workload (added 2026-12-21, operator request 11:45)

The three builds are preserved unchanged.

**How the estimated overhead is validated on hardware.**

- `LOG_TIMING`'s service maximum is measured with TIMER2, in the uninstrumented images and their TI builds alike.
- The session runs the same procedure (60 s bind load) on TFIX1 and TFIX1-TI, and on USBCTL2 and USBCTL2-TI.
- `p51_validation.py` writes `overhead_validation.json` into the evidence folder. For each pair it gives the median of
  the per-window service maxima, and the difference.
- **Criterion:** |difference| ≤ 5 µs. That is the emulated estimate of ≤ 1.25 µs per call, plus TIMER2's 0.5 µs
  ticks, plus window-to-window jitter.
- Two direct measurements back this up:
  - `TI_INFO.a`, the cycles of one CYCCNT read pair;
  - M5, DWT vs TIMER2 agreement per window.
- Tests: a self-test pair passes; a fabricated +20 µs instrumented series fails.

**Does the passive USBCTL2-TI stage exercise the control workload? No.**

- It sends nothing, so the command path never runs: parse, execute, format the reply.
- Its numbers bound USBCTL2's idle cost only.

**The gated stage that does: `TI-USBCTL2-LOAD`.**

- Procedure: HELLO, then STATUS (read-only; the most expensive reply, 8,976 emulated instructions (correction, independent review R-05: 8,976 is one state; the maximum per call over all states is 9,315 for c2, 9,643 for c3x r1, 9,696 for r4/r5; for USBCTL3 see takeover/verification/USBCTL3_REPORT.md §5)) every 100 ms during 60 s of bind load.
- No ARM, SET or APPLY.
- Checks:
  - L1: firmware id;
  - L2: STATUS answered ≥ 90 %, ≥ 300 polls;
  - L3: bind load present;
  - L4: clock agreement;
  - L5: worst service call under the 1,500 µs guard;
  - L6: margin ≥ 500 µs, none negative;
  - L7: lost-compare detector agrees with the A0 method.
- **Gate:** the tool refuses this stage unless `--accepted-review` (launcher `-AcceptedReview`) names a verdict file
  saying ACCEPT for USBCTL2 `5a45c491…`. A REJECT, a missing file, or a verdict for another image is refused.
- It reuses the USBCTL2-TI image, so it costs no extra flash when run right after step T3.
- It still requires hardware authorization.


## 11. Is a 5 µs cross-run overhead criterion supported? No. Revised (2026-12-21, operator decision 12:07)

**Measured on real hardware data**: the preserved R2 bind-load capture, 55 one-second windows.

| Per-window `LOG_TIMING` field | min | p25 | median | p75 | max |
|---|---:|---:|---:|---:|---:|
| service max (µs) | 169 | 212 | 222 | 225 | 234 |
| p99 (µs) | 200 | 400 | 400 | 400 | 400 (bucketed: no resolution) |
| late max (µs) | 0 | 40 | 41 | 41 | 42 |

- Two bootstrap resamples of the *same* run differ in median service max by −5…+5 µs (95 %) and −6…+7 µs (99 %).
- The two halves of the capture differ by 8 µs.

So a ±5 µs cross-run criterion sits **at the noise floor**:

- it cannot resolve the expected 0.6–1.25 µs;
- it fails a perfect build about 5 % of the time, or more if conditions drift;
- maxima are the least stable statistic.

**Revised criteria** (implemented in `p51_validation.py`):

| Check | What | Why |
|---|---|---|
| **M11 (primary)** | In each window of one TI capture: `LOG_TIMING` service max (TIMER2, includes the two probe calls) − `TI_SVC` wall max (DWT, excludes them). Distribution over the about 120 idle and load windows. Pass: median in [−1, 3] µs and p90 ≤ 4 µs | paired on the same calls: no between-run noise; directly the probe cost (+ TIMER2's <1 µs truncation) |
| Cross-image guard | median of per-window service max, reference vs TI build, same session; bootstrap 95 % CI (4,000 resamples, fixed seed) must stay within ±15 µs | catches gross unexpected overhead; its ±5 µs noise is reported, not used as the threshold |
| **M12** | min/p10/p50/p90/max over all windows: service wall, margin, interrupt share | distributions instead of single maxima |
| `TI_INFO` | cycles of one CYCCNT read pair | direct, per capture |

**Instrumentation not covered by M11:**

- the 18-instruction probe at RF-callback entry;
- the 21-instruction USART2 wrapper.

They are bounded by their instruction counts (≤ 0.5 µs and ≤ 0.6 µs at CPI 2); their effect on lateness is below
`late_max`'s observed spread (0–42 µs).

**Repeated measurements.** Every TI stage records about 60 idle and about 60 load windows, so each criterion is a
distribution. Repeating a stage adds windows to the same evidence folder, and `overhead_validation.json` uses all of
them. Sample-size guidance: about 60 windows per side gives the ±5 µs median resolution above. Halving the noise
needs about 4× the windows, roughly 4 minutes of bind load, which is not worth the bench time for a ±15 µs guard.

**Instrumented c3x.** `ctl3x-ti` (`cea5b892…`, 69,052 B, `fw/images/experimental/ctl3x-r4-ti`) is c3x r4 plus the
same probes.

- The functional change (ctl3x) and the instrumentation (`-ti`) stay separately identifiable.
- `compare_compiled.py`: only the three probed functions differ.
- `test_ti_emulated.py`: PASS.
- Same probe cost (45 / 18 / 21 instructions).
