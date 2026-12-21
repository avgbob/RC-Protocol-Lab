# P51 diagnostic option propagation, hardware follow-up

> **R2 correction.** The option-gate image `0d42c629` (`option-gate-build/`) was built with the pre-R2 amalgamation, which did not compile this `Multi_Protos.ino` change. Its linked protocol table still advertises SGF22 as OPTION_NONE (verified by decoding the image; see `consolidated-build-r2/logs/protocol_table.log`). The image could not show the Option field. The first image that advertises it is `consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin`.


## Preserved observation

The operator tested `P51_BENCH_ONLY_UNVALIDATED_AETR.bin`, SHA-256 `7298e090a06c41d558d794a89c7d62c8c59335a1ef7671b48a88bb7579118d99`, on an IRX4 Plus and Q X7 with aircraft off. A capture starting about 73 seconds into the module timer reported 19 earlier drops and then 61 consecutive metrics. A capture opened before External RF had zero recorded loss. Menu navigation reported identities `080014/8F`, `090013/F1` and `41000F/72`. Final RX07 emitted `IDENT`, `RECONNECT`, `FLIGHT_START` for `090013`. Idle `LOG_METRICS.a=2` measures maximum event-enqueue time only; `b=0` is instantaneous queue depth.

Two option-1 captures continued to contain only metrics, 30 in 30 seconds and 42 in 45 seconds. The operator supplied these raw records:

```
P,153,636411864,LOG_METRICS,2,0,0,*08
P,183,718686495,LOG_METRICS,2,0,0,*06
```

The final `0` before the empty raw field is `LOG_METRICS.c`, the module's current `option`. Both lines have valid reported checksums and show `option=0` **at emission**. They do not demonstrate that the metrics gate ignored option 1. No ordinary RX07 events were expected after its one-time initialization with the aircraft absent, so their absence alone did not demonstrate suppression.

## Source-level path and root cause

* `Multi_Protos.ino` advertised SGF22 with `OPTION_NONE`. `Multiprotocol.h:1314–1316` defines this as a hidden field, while `OPTION_OPTION` exposes an Option field. The diagnostic design had assumed EdgeTX would send an adjustable 0/1 option despite the advertised metadata. This is the **confirmed metadata defect**.
* `Telemetry.ino:213–216` sends the protocol's `optionType` in the MULTI status response unless an override is active. No SGF22 override is set in this source.
* `Multiprotocol.ino:1453` assigns `option=rx_ok_buff[3]` for each accepted radio serial frame. The option is not restricted to initialization. `protocol_init()` saves `prev_option` but does not replace `option`; SGF22 initialization and callbacks do not assign it. The checked source has no other SGF22-specific assignment.
* `SGF22_nrf24l01.ino:69–83` gates ordinary event creation on `option != 1`. In the tested image, `p51_service()` also gates periodic metrics on `p51_recording()` and writes `option` into `LOG_METRICS.c`. Therefore a new metrics line with `c=0` means the runtime gate saw option 0.

The two captures prove the module had option 0 at the quoted instants. They do **not** preserve the Q X7-to-module MULTI serial byte 3, so whether EdgeTX transmitted zero, never exposed a usable option, or changed its outgoing value cannot be separated by those captures. The metadata defect is sufficient to make the documented radio option control unreliable; it does not prove a faulty serial decoder. The correction advertises `OPTION_OPTION` only when `P51_DIAG_USB` is compiled. Production SGF22 metadata remains `OPTION_NONE`.

## USB paths and separate pending-output issue

`p51_record()` is the sole ordinary diagnostic enqueue path. The service function formats one queued record at a time and copies up to 64 bytes through nonblocking `usb_cdcacm_tx`; a partial line is retained for a later call. In the tested image, a line already pending when `option` became 1 could still drain, and a deferred `LOG_OVERFLOW` could be emitted because that service branch had no option gate. These are **source-proven pending-output behaviors**, separate from the observed periodic metrics. This correction makes option 1 discard queue, pending line and deferred drop report before any USB copy. It does not change RF callback scheduling, radio settings, identities or nine experiment presets. Turning logging back on starts a fresh diagnostic stream; a live transition may show a sequence gap where queued records were deliberately discarded. Use distinct recorder captures for each setting.

The recorder previously labeled option-1 captures containing metrics as `incomplete_evidence`. It now labels any valid diagnostic events in an option-1 capture `unexpected_logging_while_disabled`, without calling valid records transport loss. Corruption and overflow remain separate classifications. A capture containing an option transition must be segmented or labeled with the actual per-period setting; the recorder's `--option` describes the entire capture.

## New bench-only image

* Source correction commit: `35b400c` (option metadata, isolated service gate and recorder/tests)
* Image: `option-gate-build/P51_BENCH_OPTION_GATE_UNVALIDATED_AETR.bin`
* Size: 61,588 bytes; SHA-256 `0d42c629ed999226335393dc13789b9d7ff7ea05e3b5ef182fea59bff2aa9512`
* Compiler: xPack ARM GCC 8.3.1; STM32F1 board package 1.3.1; pinned build objects and `bootloader_20.ld`. The image ends in the 24-byte MULTI signature. Exact object/source hashes and command log are in `option-gate-build`.
* The tested `7298…d99` image and original `a625…077d` kit image remain unchanged.

Offline checks: stage verifiers 1–4 and 6 pass; 17 scheduler/option tests and 11 recorder tests pass. The option tests cover startup disabled, live transition, pending line, periodic metrics, overflow suppression and re-enable. These are source-aligned behavioral tests, not a physical EdgeTX serial capture. The new image has **not** been hardware tested. No RF timing safety, P51 binding, or contributor readiness is established.

For the next operator review, the discriminating observable is MULTI serial byte 3 on the Q X7-to-module connection paired with `LOG_METRICS.c`, or a fresh capture after the radio visibly exposes Option 1 using the corrected metadata. No additional RF aircraft capture is needed for this option-path question.
