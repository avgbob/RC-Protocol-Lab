# P51 hardware validation: one bench session, one evidence package

> **NOT YET CLEARED FOR HARDWARE.** The package now carries **USBCTL2** (`5a45c491…`), which corrects IV-F001/F002/F003/F012. It was implemented and self-checked in one session. Run it only after a separate reviewer accepts it: see `takeover/HARDWARE_READINESS.md`. The earlier package (`01a1fcf1…`, with USBCTL1 `510b8ec1…`) is superseded for hardware.

Takeover Milestone D. This replaces the separate first-test, idle-capture and TFIX1 procedures as the thing to run. `FIRST_HARDWARE_TEST.md` and `HARDWARE_VALIDATION_CHECKLIST.md` stay as the detailed rationale. **Nothing here has been run on hardware.** The tool and this procedure were rehearsed offline against the protocol model and the firmware's own control core.

## What you need

- IRX4 Plus module and EdgeTX radio, with the PC on USB.
- **The P-51 unpowered, propellers removed, motors disconnected, for the whole session.**
- The package `P51-Hardware-Validation-Package.zip` (images, tool, this file).
- Python 3.8 or newer. pyserial is bundled; no pip install.
- About 25 minutes including two flashes; about 35 minutes and five flashes with the instrumented timing stages (TI-*).

**Radio model page, set once for the whole session:** External RF = MULTI, SGF22, subtype F35, AETR, **RX 00, Option 2**. Option 2 behaves exactly like 0 on R2-family images (R2, TFIX1), so nothing on the model page changes between the two images. The only model-page change is the deliberate veto test (U5), which the tool prompts for.

## Sequence

| Step | Where | Time | Transmitter actions |
|---|---|---|---|
| 0. Rehearsal: `.\Run-Validation.cmd -SelfTest` (both packages of stages) | PC only | 2 min | none |
| T1. Flash **R2-TI** (`images\P51_R2_TI1_…`), then `.\Run-Validation.cmd -Stage TI-R2 -Port COM4` | bench | ~2 min | RF on · Bind |
| T2. Flash **TFIX1-TI**, then `-Stage TI-TFIX1` | bench | ~2 min | RF on · Bind |
| B. Flash **TFIX1**, then `.\Run-Validation.cmd -Stage TFIX1 -Port COM4` | bench | ~2 min | RF on · Bind |
| T3. Flash **USBCTL2-TI**, then `-Stage TI-USBCTL2` | bench | ~2 min | RF on · Bind |
| T3b. **Gated:** only with a separate reviewer's ACCEPT for USBCTL2. Same USBCTL2-TI image, no extra flash: `-Stage TI-USBCTL2-LOAD -AcceptedReview <verdict.md>` (HELLO + STATUS every 100 ms under bind load) | bench | ~2 min | RF on · Bind |
| A. Flash **USBCTL2** (`images\P51_R2_USBCTL2_…`), then `.\Run-Validation.cmd -Stage USBCTL1 -Port COM4` (the stage keeps its name) | bench | ~6 min | RF on · Bind · end bind · Option 2→0 · Option 0→2 · USB unplug/replug |
| C. Flash your normal firmware back; RF off | bench | | |
| Return `validation\P51-validation-evidence.zip` | | | |

The T stages are **measurement only**: they run instrumented builds that measure service time, callback margin, interrupt share and lost compares directly (`takeover/timing/TIMING_INSTRUMENTATION.md`). They are passive: nothing is sent to the module. Steps T1, T2 and B do not depend on the separate review of USBCTL2; T3 and A carry the USBCTL2 code and wait for it. All of it waits for authorization to operate hardware. If only part is authorized, keep this order and stop where the authorization ends.

### Revised matrix (operator decision 12:07): if review accepts c3x, USBCTL2 is not flashed

The separate review decides which control candidate goes to the bench. Only that candidate's steps run.

| Path | Flashes | Steps |
|---|---|---|
| **c3x accepted (preferred)** | 4 + restore | T1 R2-TI · T2 TFIX1-TI · B TFIX1 · **T3c** c3x-TI: `-Stage TI-C3X`, then (same image) `-Stage TI-C3X-LOAD` · **Ac** c3x: `-Stage C3X` (the full U-check set against `fw=p51r2c3x`, plus R1 `NEED_HELLO` before HELLO and R2 a fast close/reopen leaves nothing stale) · restore |
| USBCTL2 accepted, c3x not | 4 + restore | T1 · T2 · B · T3 + T3b (USBCTL2-TI, passive then load) · A (USBCTL2) · restore |
| Comparative evidence required by the reviewer | 6 + restore | both columns; USBCTL2 first, so the c3x run is the last state of the module |

Every control step, passive or not, is gated in the tool on a verdict file that says ACCEPT for **that** image's hash:

- `-AcceptedReview`;
- c3x r4 `8ee0df35…`;
- USBCTL2 `5a45c491…` for its load stage.

T1, T2 and B need hardware authorization only.

**Overhead acceptance** (TIMING_INSTRUMENTATION §11). The primary check is **M11**, the paired per-window probe
cost inside one capture. The cross-image comparison is a ±15 µs gross guard with a bootstrap 95 % interval. All
stages report distributions over every window (**M12**), not only maxima.

Every physical action is a prompt that waits for Enter. Ctrl-C aborts; if control is armed, STOP is sent first. The launcher prints each image's SHA-256 and size and refuses a mismatch before opening the port. You confirm that exactly that file was flashed.

## Checks and quantitative criteria

R2 reference values come from the preserved R2 hardware capture `R2-bind-load-rx00-20261220-231839` (RX00, option 0, Bind, 60 s, aircraft not bound). They are recomputed by this tool's analyser in `tests/test_validation_tool.py`.

### Stage A: USBCTL2 (`5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2`, 67,916 B)

| ID | Check | Pass |
|---|---|---|
| U1 | Identity and capabilities (read-only) | `fw=p51r2c2`, `CAPS;p=1;pr=0-9;lm=120;lk=2000`, `tx=RX00 opt=2`. A module answering `p51r2c1` is refused as superseded before anything is armed |
| U2 | Idle service cost, 60 s, no commands sent | `service_max_us` ≤ 500 (R2 idle 177–233) |
| U2b | Idle callback lateness | `late_max_us` ≤ 10 (R2 5) |
| U3a/U3 | Four confirmations, then the control lifecycle: firmware refusals (SET before ARM, ARM without confirmations, reserved BIND, bad checksum, reused seq), ARM, apply RX01 confirmed by STATUS **and** by IDENT 090013 in the log, STOP and revert to 080014, link watchdog (`REVOKED_LINK` after 2 s silence), lease expiry (`REVOKED_LEASE`) | all 14 steps |
| U3b | **IV-F001 on hardware**: APPLY and STOP in one USB write | epoch unchanged, no IDENT record, `act=RX00` (no restart) |
| U4 | Bind load present | ≥ 1,500 A0 intervals in 60 s (R2: 2,829) |
| U4b | **Service execution time**: wall time per `p51_service()` call including interrupts (`LOG_TIMING` a, measured with TCNT1), with STATUS (the costliest reply: 8,976 instructions in c2, against 8,411 in c1 (correction, independent review R-05: 8,976 is one state; the maximum per call over all states is 9,315 for c2, 9,643 for c3x r1, 9,696 for r4/r5; for USBCTL3 see takeover/verification/USBCTL3_REPORT.md §5)) every 100 ms during the A0 bind load | < 1,500 µs, a hard limit: `loop()` starts a call only with more than 1,500 µs left (TIMING_BUDGET.md). Offline range 130–600 µs; R2 under load 234 µs |
| U4f | **Callback margin** after a service call. Lower bound = 1,500 − service max; this is guaranteed by the guard, not measured per call | ≥ 500 µs, i.e. service max ≤ 1,000 µs. A direct per-call margin needs the instrumented build (`P51_TIMING_INSTR`, IV D-10), which is not built |
| U4g | Service p99 under load (`LOG_TIMING` b, bucketed) | ≤ 500 µs |
| U4c | Bind-poll lateness under load | ≤ 65 µs (R2 42; R-2 bind-poll allowance) |
| U4d | STATUS replies under load | ≥ 95 % answered, 0 bad lines |
| U4e | TIMER2 lost-compare rate (USBCTL1 keeps R2's scheduler) | reported. FAIL only if above 2× R2's rate (152/2,829), which would mean the control service perturbs the scheduler |
| U5/U5b | **Radio veto**: armed with RX01 applied, change Option 2→0 at the radio | `REVOKED_OPTION`, arm=0, eff=RX00, IDENT 080014 in the log |
| U6 | **USB loss**: armed with RX01 applied, the host disappears without STOP; you unplug and replug | after reconnect, the unsolicited `REVOKED_USB` is read, then STATUS shows arm=0 and eff=RX00 |

### Stage B: TFIX1 (`b3be0d3549e1cc2467e16f4c4c9e8a101b8d378d749ebb320289f8f16557f26b`, 63,076 B)

Passive: the tool sends nothing to this image.

| ID | Check | Pass |
|---|---|---|
| T1 | Not a control image | 0 `Z,` lines |
| T2 | Bind load present | ≥ 1,500 A0 intervals |
| T3 | **No TIMER2 lost compare** | 0 A0 intervals of 15,910 + 32,768 ± 300 µs. If TFIX1 lost compares at R2's rate (5.4 %), seeing 0 in 1,500 intervals has probability below 10⁻³⁵, so one minute is decisive for "rate reduced". It is not proof of zero over long runs |
| T4 | A0 schedule unchanged | median 15,910 ± 3 µs |
| T5 | Service cost and lateness unchanged | ≤ 500 µs / ≤ 65 µs |
| T6 | A0 DONE/TIMEOUT alternation | reported only. This is a separate mechanism (radio power-down) and is not expected to change |
| T7 | Capture integrity | 0 bad lines, 0 logger drops |

### Instrumented timing stages (T1–T3): checks M1–M10

| ID | Check | Criterion |
|---|---|---|
| M1 | TI records in every window (version 1, 72 MHz) | all windows |
| M3 | bind load present | ≥ 1,500 A0 intervals |
| M4 | probe overhead | ≤ 8 cycles |
| M5 | DWT and TIMER2 agree on service max | ≤ 3 µs, every window |
| M6 | measured service wall time | < 1,500 µs (target ≤ 500) |
| M7 | measured callback margin at service exit | ≥ 500 µs, none negative |
| M8 | lost compares: R2-TI and USBCTL2-TI detector ≥ A0-interval count (positive control); TFIX1-TI 0 and 0 | as stated |
| M9 | USART2 RX interrupt share / max | reported |
| M2, M10 | no Z lines; capture integrity | 0; 0 bad, 0 dropped |

Overhead on hardware: `overhead_validation.json` compares TFIX1 with TFIX1-TI, and USBCTL2 with USBCTL2-TI (median per-window `LOG_TIMING` service max under bind load; |Δ| ≤ 5 µs). The gated T3b checks L1–L7 measure the control-command path. See TIMING_INSTRUMENTATION §10.

M7 replaces the assumed margin bound of U4f (1,500 − service max) with a measured value. U4f stays as the check on the uninstrumented image.

## Not repeated, and why (documented technical reasons)

| Not asked for | Reason |
|---|---|
| Any R2 re-run (H1, R2 baseline) | The R2 hardware baseline already exists: 10 sessions on 20 Dec, raw `usb.raw` under `p51-v13/r2-research/evidence/`, hashes in `EVIDENCE_SHA256SUMS`. This tool's analyser reproduces its figures exactly from the raw bytes (152/2,829 lost compares, 15,910 µs, 234 µs, 42 µs). TFIX1 is compared against those figures. |
| Flashing R2 as a recovery step | Not needed for validation. Step C restores whatever you normally run. R2 stays available (`e41004b8…`) if P51 diagnostics continue. |
| H2/H3 (compiled-out builds equal R2; no new code on the RF path) | Offline facts. Both compiled-out builds are byte-identical to R2 (rebuilt bit-exact during the takeover). The ELF function diff and an independent call-graph check (`independent-verification/`) show that control code is unreachable from `SGF22_callback` and from interrupt vectors. |
| H9 (power-cycle while armed) | Control state is RAM-only, and `init()` clears it at boot, so a reset cannot come up armed. This is static evidence. A power cycle would add a transmitter interaction without discriminating anything. |
| H8 (throttle never above minimum) | Protocol 1 has no throttle, channel or surface verb (CONTROL_PROTOCOL.md). Presets change only identity and bind timing. The aircraft stays off, so there is nothing to measure. |
| A separate "first test" and a separate 10-minute idle capture | Folded into stage A (U2, U3). The idle capture is shortened from 600 s to 60 s, matching the R2 sessions it is compared with. |
| A second TFIX1 session or a 30-minute TFIX1 capture | One 60 s bind load is decisive for the rate comparison (T3). Long-duration reliability is a different question (below). |
| `P51_V13_STOCK_ID_AETR.bin` | Contributor recovery image for aircraft-on tests. This session is aircraft-off and never binds an aircraft. |

## §17: is a 25 s first session adequate?

**No, not for timing.** The original first test runs about 25 s and sends STATUS only a few times, with no RF workload, so it never measures the worst case: the most expensive reply during the heaviest RF schedule. U4 adds that measurement, about 600 STATUS replies during 60 s of A0 bind traffic. The governing quantity is not the earlier "430 µs against a 500 µs target" (IV-F005): it is the 1,500 µs `loop()` guard. So U4b judges measured execution time against the guard, and U4f judges the margin it leaves.

**What this session establishes:**
- functional control, the radio veto and USB loss on real hardware;
- worst-case service cost under the bind workload;
- the scheduler fix at the rate level.

**What it does not establish:**
- long-duration reliability (hours);
- behaviour with an aircraft bound or in flight;
- flight safety of any kind.

Those stay hardware-pending. Nothing here authorises aircraft-on control.

## If something fails: where the fault lies

| Symptom | Most likely area |
|---|---|
| The launcher refuses the hash | Wrong file: stop, nothing was opened |
| U1 gets no reply / T1 sees `Z,` lines | Wrong image flashed, or wrong COM port |
| U1b `opt` ≠ 2 or `tx` ≠ RX00 | Radio model page |
| U3 refusals wrong, U5/U6 not revoked | Firmware control logic. Stop; send the package |
| U4b/U4c above limits | Timing: firmware service cost (USBCTL1 not usable as is) |
| U4d replies missing, bad lines | USB transport or host stall: retry once on another USB port. If it repeats, it is firmware backpressure |
| U4 or T2 too few A0 intervals | Bind not pressed or ended early: rerun that stage |
| T3 > 0 | TFIX1 does not remove the lost compare on hardware. Send the package |
| T4 changed | TFIX1 altered the RF schedule. Do not use it |

## Return

Send `validation\P51-validation-evidence.zip`. It holds, for each stage:
- the raw USB bytes;
- the timestamped event log;
- `result_*.json` (every check, measured value and criterion, the R2 baseline used, image hash);
- a `SHA256SUMS.txt` over everything.

The launcher prints the ZIP's own SHA-256.
