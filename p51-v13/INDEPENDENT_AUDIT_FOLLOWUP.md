# Independent audit follow-up at bcb056cc

> **Correction (claude/p51-diagnostic-corrective-implementation).** "`TXRX_OFF` … lowers CE": on STM32 builds `NRF_CE_off`/`NRF_CE_on` are empty macros (`Pins.h` 254–255), so no source-level CE operation toggles CE; that CE is held active on the IRX4 Plus is a board-level statement from the F35 calibration report, not an electrical measurement here. `TXRX_OFF` writes STATUS and CONFIG=0 only.


## Readiness

**Contributor kit is not ready for a diagnostic operational trial.** The existing binary is preserved unchanged at SHA-256 `a6252868aa24b36f5d4e35a26317af4d441df3edb177a3874127e772a621077d`. No firmware was built. Host-only recorder corrections are in a separate audit commit. The operational USB service defect requires a firmware correction and a measured service-time bound before a reviewed rebuild.

## P0 logger starvation

`buildsrc/Multiprotocol/Multiprotocol.ino:805` calls `p51_service()` only if `diff > 10000` half-microsecond timer ticks, or more than 5,000 µs. The operational callback period in `SGF22_nrf24l01.ino` is 3,970 µs total. Its send, TX poll and RX listen phases divide that period further. Consequently no sustained operational callback gap can satisfy the gate, even with zero callback execution time. This is a proof of zero operational drain rate from the scheduler, independent of USB speed. A callback emits one OP_REPLY record when RX_DR is present, up to 1,000,000/3,970 = 251.89 records/s if every packet receives a frame. The 64-record ring holds at most 63 events, so at that rate it fills in about 250 ms after the bind phase drains. Backpressure makes the bind-phase drain rate zero too. `test_scheduler_service.py` exercises bind, confirmation, sustained operation, reconnect, backpressure and logging-disabled schedules; its 1,000-cycle full-reply test gives 937 dropped events and zero service calls. This is a scheduler model using source constants and delay sequence, not a measured MCU service time.

The minimal firmware correction is a bounded service slot in the operational scheduler's long remainder, with a measured worst-case `snprintf` and nonblocking USB chunk cost, a margin for `Update_All()`, interrupt latency and RF callback work, and an explicit per-slot byte budget. Merely changing 5,000 to a smaller threshold has no demonstrated deadline safety. The current `p51_service()` may format up to 112 bytes and call `usb_cdcacm_tx` once for up to 64 bytes; the SDK does not provide a measured upper bound for that call under USB backpressure. A safe implementation should separate formatting from the RF deadline or bound it experimentally, and make the USB write nonblocking with explicit max execution time. No such firmware change was applied pending review.

## Recorder corrections

`Progress` now accepts the RX preset and logging option. RX07/RX08 are classified as operational-only reconnect, including valid replies, no replies, incomplete entry and unexpected A0/A1 activity. Their recommendation never asks for binding. The launcher uses reconnect instructions for those presets and displays the saved summary stage after capture-boundary errors. Integrity labels now distinguish logging disabled, no diagnostic data, incomplete evidence, complete captured sequence and corruption or overflow. An identity-echo mismatch remains a valid RF observation and no longer sets `data_loss`. Parser checks event-specific width and value bounds. Eight recorder tests pass, including four new behavioral cases. A complete *capture* label only means the logged diagnostic sequence has its expected endpoints and no detected transport loss. It cannot certify continuous RF reception or a successful aircraft bind.

## Radio state fidelity

Original V13 `F35_CONFIRM_A1` calls `F35_send_bind(0xA1)`, decrements the bind counter, optionally invokes `F35_start_flight` on the fourteenth call, and returns the 15,910 µs period. It does not poll TX_DS or set TXRX_OFF between A1 calls. At the pinned audit commit RX00/RX01/RX02 instead entered `F35_CONFIRM_WAIT_TX` after every A1, polled TX_DS and called TXRX_OFF. On the selected 1 Mbps XN297_NRF path, `TXRX_OFF` clears STATUS, writes CONFIG=0 and lowers CE. It is a real radio power-down. The new source correction restores the original confirmation radio path for RX00/RX01/RX02 and RX05. The historical CONFIRM_LISTEN image's exact source is absent from the available kit and workspaces; its timeout pattern cannot justify a specific timeout modification.

## Verification and provenance

At the pinned branch, verify_stage1, 2, 3 and 4 pass. All eight current recorder tests and four scheduler tests pass after the host corrections. `verify_stage6.py` **fails** on `_Config.h` before it reaches package checks. Independent comparison found 142 manifest entries that match a CRLF version of their checked-out LF source, ten exact matches and one unresolved `Multi.txt` mismatch. The firmware file hash and 24-byte signature are valid, and the contributor ZIP hash is `44fa5acb6068f7af0ea0b30247599f1c2fd9db33f3f7639e15cb02e03223f079`. The source-hash manifest cannot certify a reproducible build from this checkout. Build provenance also depends on preserved precompiled board objects in `build-base` and a particular STM32F1 board package and GCC version. The non-diagnostic production firmware repository was not edited. Its pinned V13 `XN297_EMU.ino` blob remains `9cea671f7239826e25d68b141897a5302b5dda6e`; this audit did not claim whole-firmware binary equivalence.

The ZIP passes integrity checking. Its 18 file entries exactly match the contributor-kit tree, and its embedded firmware bytes equal the checked-out binary. This verifies package contents, while the source manifest discrepancy still prevents a reproducibility claim.

No identity preset or experimental sequence was changed. No hardware was flashed and no RF was transmitted.
