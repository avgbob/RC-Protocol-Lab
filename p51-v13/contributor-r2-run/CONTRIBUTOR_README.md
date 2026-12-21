# P51 R2 contributor review package

Bench-only diagnostic. R2 has been exercised on an IRX4 Plus without an aircraft; P51 binding has not been validated. Remove the propeller or disconnect motors, restrain the aircraft, keep throttle minimum, and retain the stock transmitter. Stop on USB corruption, unexplained loss, missing firmware hash or unexpected actuation.

Firmware: `consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin`, 63,060 bytes, SHA-256 `e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4`. Source `f8055a8`; artifact `897aca5`. One image contains all RX presets.

Before any aircraft test, confirm access to the **original** known-working `P51_V13_STOCK_ID_AETR.bin` with SHA-256 `5c2772aacfa46c056efb48ab847a1181cbd09258b63011028e1c60291a262547`, and to the stock transmitter. The recovery image is **not included** in this package. The operator must supply and authenticate their own copy.

On Windows PowerShell from `p51-v13/contributor-r2-run`:

```powershell
(Get-FileHash ..\consolidated-build-r2\P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin -Algorithm SHA256).Hash.ToLower()
powershell -ExecutionPolicy Bypass -File .\Run-P51-Step.ps1 -Step D1 -Rx 8 -Port COM4 -Seconds 90
```

Read `P51_FIRMWARE_SELECTION.md` before choosing the next conditional step. The script only records USB; flashing and EdgeTX/RF actions are manual. Each run gets a timestamped capture folder and ZIP containing raw USB, events, summary and decision JSON. Preserve aircraft observations separately. A `capture_usable` flag checks serial markers, unexplained gaps, malformed records and trailing bytes; it does not certify that binding or operational control occurred. A0 timeout alone is not a setup fault. A 50/51 reply alone is not identity commitment. The original stock handoff has a 47–81 second recording blind interval; an unobserved control initialization remains an open explanation for post-confirmation failure.
