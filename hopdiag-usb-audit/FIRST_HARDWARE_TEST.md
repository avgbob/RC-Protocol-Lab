# First hardware test: USBCTL1 image (BENCH-ONLY, HARDWARE-UNVALIDATED)

**Nothing in this document has been run on hardware.** It is the procedure for the first run.

**Run it with the aircraft off:** P-51 unpowered, propellers removed, motors disconnected. The transmitter needs to be touched three times: model settings, External RF on, External RF off.

## Images

| Image | Bytes | SHA-256 | Headroom | Content |
|---|---|---|---|---|
| `fw/images/ctl-on/P51_R2_USBCTL1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin` | 67,716 | `510b8ec18043cf885cc2b214fd402e7f6e239dc70f053851b131fee122d1d1cc` | 53,092 | R2 + optional USB control (protocol 1). Scheduler unchanged |
| `fw/images/tfix/P51_R2_TFIX1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin` | 63,076 | `b3be0d3549e1cc2467e16f4c4c9e8a101b8d378d749ebb320289f8f16557f26b` | 57,732 | R2 + TIMER2 correction only. No control code |
| R2 (recovery) `p51-v13/consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin` | 63,060 | `e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4` | 57,748 | Unchanged |

**Provenance:**
- Source commit `a08b0c0` (clean tree).
- Pinned recipe `p51-v13/build_bench_reproducible.py`: xPack gcc 8.3.1-1.4, STM32F1 core 1.3.1, the same pinned objects as R2.
- Per-image `BENCH_PROVENANCE.json`, `firmware.map` and `firmware.elf.xz` sit next to each image.
- `fw/build_variants.py` rebuilds all five variants. It asserts that both compiled-out variants equal R2 byte for byte.

**Offline evidence:** `DEVELOPMENT_STATUS.md`. There are no hardware results.

Keep the two images apart: USBCTL1 carries the scheduler defect unchanged, and TFIX1 has no control. This lets the effect of each be measured on its own.

## 0. Before flashing (PowerShell, from the repository root)

```powershell
(Get-FileHash .\hopdiag-usb-audit\fw\images\ctl-on\P51_R2_USBCTL1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin -Algorithm SHA256).Hash.ToLower()
(Get-Item .\hopdiag-usb-audit\fw\images\ctl-on\P51_R2_USBCTL1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin).Length
py -3 .\hopdiag-usb-audit\host\p51ctl_host.py --selftest first-test --out .\p51ctl_runs\selftest
```

**Pass:**
- the hash is `510b8ec1…d1cc`;
- the size is 67,716;
- the selftest prints `ALL STEPS PASSED`. The selftest runs against the protocol model only; it checks the tool and Python, not the module.

Stop if any of these fails.

## 1. Flash and set up (transmitter interaction 1)

1. Flash the USBCTL1 image with your usual method.
2. Power-cycle the radio with the module fitted.
3. Model page: External RF = MULTI, SGF22, subtype F35, AETR, **RX = 00, Option = 2**.
   - Option 2 keeps R2 logging on (exactly as 0) and permits computer control.
   - R2 already showed that EdgeTX passes option values other than 0 and 1 (R2 step 0-4 used 5).
4. Check that the P-51 is unpowered.

## 2. Probe (read-only; RF may be off)

```powershell
.\hopdiag-usb-audit\host\Run-P51CTL.ps1 -Port COM4 -Action probe
```

**Pass:** the report shows `fw=p51r2c1`, `CAPS;p=1;pr=0-9;lm=120;lk=2000`, and STATUS with `opt=2;tx=RX00`.

## 3. First test (transmitter interaction 2: External RF on)

Turn External RF on. The module now transmits on the bench, and no aircraft is powered. Then:

```powershell
.\hopdiag-usb-audit\host\Run-P51CTL.ps1 -Port COM4 -Action first-test
```

The tool asks four questions; answer each with YES. It then runs about 25 s with no further transmitter interaction:
- identity checks and negative checks (no RF effect);
- ARM 30 s → apply RX01 → the log must show an IDENT record with 090013 → STOP → the log must show the revert to 080014;
- watchdog test: apply RX01, go silent for 3 s → `REVOKED_LINK`, then the revert;
- lease test: ARM 5 s with keep-alive → `REVOKED_LEASE`.

**Pass:**
- `ALL STEPS PASSED`;
- no bad lines;
- `service_max_us` from the module's own LOG_TIMING is reported. **This is the first hardware measurement of the control cost.** The offline estimate for the most expensive reply (STATUS, 8,715 instructions in emulation) is about 430 µs. That figure scales the emulated count by R2's hardware 215 µs per 4,396 instructions. Below 1,000 µs is required, and below 500 µs is the R2 design target.

## 4. Idle-cost capture (no commands)

```powershell
py -3 .\hopdiag-usb-audit\host\p51ctl_host.py --port COM4 capture --seconds 600 --out .\p51ctl_runs\idle
```

Compare `service_max_us` and `late_max_us` with the R2 values (214–216 µs, 5 µs). Then turn External RF off (transmitter interaction 3).

## 5. Report

Send the whole `p51ctl_runs` folder (captures and JSON reports), the hash output, and a photo of the model page.

## TFIX1 (separate session, separate flash)

Flash the TFIX1 image instead (check its hash first). Run the same bind and flight session as the Phase 5 R2 capture, then:

```powershell
py -3 .\hopdiag-usb-audit\host\p51ctl_host.py --port COM4 capture --seconds 1800 --out .\p51ctl_runs\tfix
```

- `timer2_wrap_signature` counts A0/A1 send intervals that are one timer period (32,768 µs) longer than usual.
- R2 produced 152 such wraps in Phase 5. A result of 0 over a comparable session supports the fix, but is not proof.
- The A0 alternation is a separate mechanism (radio power-down) and is **not** expected to change with TFIX1.

## Recovery to R2

Flash `p51-v13/consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin` (hash `e41004b8…52e4`, 63,060 bytes) with the same method. Then power-cycle the radio. Option 2 behaves like 0 on R2, so the model settings can stay.
