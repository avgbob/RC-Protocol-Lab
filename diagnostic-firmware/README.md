# P-51 and Workbench firmware images

Every firmware image built during the SAYZON P-51 bind investigation and the Experiment Workbench work in this repository, collected in one place with what each one is and how far it has been tested. 27 images, all for the same target.

**These are research builds, not releases.** None is a flight firmware. Only one, `V13 STOCK_ID`, has a reported P-51 bind, from a single contributor run.

## Before you flash anything

- **Target:** iRangeX IRX4 Plus and other MULTI-Module STM32F103CB boards with the standard bootloader, AETR channel order, native USB. Set the external module to MULTI / SGF22 / F35.
- **They transmit.** Every image here sends on 2.4 GHz as soon as the radio enables the module. Use them only with aircraft you own, on a bench.
- **Remove the propeller or disconnect the motors**, and keep the aircraft's stock transmitter off.
- **Keep a known-good module firmware on the radio's SD card** so you can restore it with EdgeTX "Flash external module". Within this series the recovery image is the consolidated R2 build.
- **A bind can overwrite the identity the aircraft has stored.** Afterwards the stock transmitter may need to be bound again.
- No warranty of any kind. See the licence.

## What the status column means

| Status | Meaning |
|---|---|
| Bench-run | The image has run on a real module with an aircraft on the bench. The note says what happened. This is not an acceptance. |
| Bench-run, aircraft off | It has run on a real module with no aircraft powered. |
| Emulation only | Built and tested offline, on the compiled image in an emulator. No hardware run is recorded. |
| No hardware run recorded | The build's own records show no hardware run; whether anyone flashed it is not recorded. |

"Accepted as software, in emulation" means an independent review passed the compiled image in emulation. No image here has a hardware acceptance. File names that say `HW_UNVALIDATED` or `SUBMITTED` are the original names and are kept unchanged, so hashes and provenance records still match.

## The presets

From the configurable diagnostic onward, the EdgeTX receiver number selects a preset:

| RX | Identity | A1 packets | Extras |
|---|---|---:|---|
| 0 | `08 00 14` (stock P-51) | 14 | |
| 1 | `09 00 13` | 14 | |
| 2 | `09 00 13` | 28 | |
| 3 | `09 00 13` | 28 | listen |
| 4 | `09 00 13` | 28 | stock grid, listen |
| 5 | `41 00 0F` | 14 | |
| 6 | `41 00 0F` | 28 | stock grid, listen |
| 7 | `09 00 13` | 0 | reconnect only (no bind) |
| 8 | `08 00 14` | 0 | reconnect only (no bind) |
| 9 | `08 00 14` | 14 | cold A1 (consolidated builds onward) |

- **Stock grid:** two extra A0 packets after the acknowledgement, with A1 sent on the A0 timing grid.
- **Listen:** a 700 µs receive window after each A1.
- **Cold A1:** the radio is powered down after each A1.
- **Reconnect only:** flight packets with no bind frames, to test whether the aircraft has stored that identity.

The address is `55` + identity + CRC-8 (polynomial 0x07). The hop row is the identity's byte sum mod 5 and the order is the sum AND 3, taken from the SGF22 table. These rules are confirmed on the F-35 and fit the one P-51 identity observed.


## 1. Early V13 diagnostics (20 Dec 2026)

Four compile-time variants of the F35 V13 SGF22 source with passive USB event logging. Each tests one idea about why V13 did not bind a P-51. Source: V13 at `6a9cb5a7` of `avgbob/DIY-Multiprotocol-TX-Module`, with the diagnostic SGF22 file and build script on branch `codex/p51-v13-experiment` of `avgbob/RC-Protocol-Lab` (`p51-v13/`).

| Build | Folder | What it is | Status | Note |
|---|---|---|---|---|
| **V13 STOCK_HANDSHAKE** | `stock-handshake` | V13 with the module's generated identity. After the first valid empty reply to A0 it sends two more A0 packets, then V13's 14 A1 packets. No listening during A1. | Bench-run | Reported result: no bind. |
| **V13 GENERATED** | `generated` | Unchanged V13 handshake with the module's generated identity, plus passive USB event logging. | Bench-run | Reported result: no bind. |
| **V13 STOCK_ID** | `stock-id` | V13 handshake with the identity fixed at `08 00 14` (the stock P-51 transmitter's identity). Tests identity only. | Bench-run | Reported result: bound a P-51, motor and control surfaces working. One contributor run. |
| **V13 CONFIRM_LISTEN** | `confirm-listen` | V13 handshake with the generated identity and a 700 µs receive window after each A1. | Bench-run | Reported result: no bind. |

## 2. Configurable diagnostic

One image, many experiments: the receiver number on the radio selects a preset, so nothing is reflashed between tests. Source: `p51-v13/buildsrc/Multiprotocol` in `avgbob/RC-Protocol-Lab` at the commit listed.

| Build | Folder | What it is | Status | Note |
|---|---|---|---|---|
| **Configurable diagnostic (contributor kit)** | `contributor-kit` | First single image holding nine experiments, selected by the EdgeTX receiver number RX00–RX08. EdgeTX option 0/1 turns event logging on or off. | No hardware run recorded | Superseded by the consolidated builds. |
| **Bench-only diagnostic** | `bench-only` | The configurable diagnostic rebuilt on Linux with a reworked USB logger and scheduler tests. | Bench-run, aircraft off | Logger behaviour only; no bind test. |
| **Option-gate build** | `option-gate` | Adds the logging on/off gate through the EdgeTX Option field. | No hardware run recorded | Known defect: built with the pre-R2 pipeline, so the Option field is not advertised to the radio. Superseded by R2. |
| **Consolidated bench image** | `consolidated` | One image with capture-integrity and USB-session corrections, timing and integrity instrumentation, passive A1 completion, and the RX09 cold-A1 preset. | Bench-run | Same Option-field defect as the option-gate build. Kept as the historical baseline; superseded by R2. |
| **Consolidated R2 (reference)** | `consolidated-r2` | The consolidated image rebuilt with a source-faithful pipeline: the first image in which every source change is compiled. Ten presets RX00–RX09. Every later build reproduces this image byte for byte when its added feature is compiled out. | Bench-run | Reference and recovery image for the series. |

## 3. USB control

R2 with a control channel over the module's USB port, so a computer can select a configuration without the radio menu. Each build is byte-identical to R2 when control is compiled out. Source: `hopdiag-usb-audit/fw/*-src` in `avgbob/RC-Protocol-Lab` at the commit listed; contract in `hopdiag-usb-audit/CONTROL_PROTOCOL.md`.

| Build | Folder | What it is | Status | Note |
|---|---|---|---|---|
| **Computer-control bench (P51_CTRL_1)** | `computer-control-bench` | First attempt at computer control over USB. | No hardware run recorded | Superseded: no lease, ignores a receiver-number change while it holds control. Kept for provenance only. |
| **USBCTL1** | `usbctl1` | R2 plus USB control protocol 1: identification, capabilities, arming with a lease, atomic SET/VALIDATE/APPLY, revocation, STOP. | Emulation only | Superseded for hardware by USBCTL2. |
| **TFIX1** | `tfix1` | R2 plus a correction to the TIMER2 compare handling in the scheduler, and nothing else. | Emulation only |  |
| **USBCTL2 (c2)** | `usbctl2-c2` | USB control with the first round of independent-review corrections. | Emulation only | Superseded by USBCTL3. |
| **R2, timing-instrumented** | `timing/r2-ti` | R2 with timing instrumentation. | Emulation only | Measurement build, never a candidate. |
| **TFIX1, timing-instrumented** | `timing/tfix-ti` | TFIX1 with timing instrumentation. | Emulation only | Measurement build, never a candidate. |
| **USBCTL2, timing-instrumented** | `timing/ctl-ti` | USBCTL2 with timing instrumentation. | Emulation only | Measurement build, never a candidate. |
| **USBCTL3X experimental** | `experimental/ctl3x` | First experimental step toward USBCTL3. | Emulation only | Experimental. |
| **USBCTL3X r4** | `experimental/ctl3x-r4` | Experimental revision 4. | Emulation only | Experimental. |
| **USBCTL3X r4, timing-instrumented** | `experimental/ctl3x-r4-ti` | Experimental revision 4 with timing instrumentation. | Emulation only | Experimental measurement build. |
| **USBCTL3X r5** | `experimental/ctl3x-r5` | Experimental revision 5. | Emulation only | Experimental. |
| **USBCTL3X r5, timing-instrumented** | `experimental/ctl3x-r5-ti` | Experimental revision 5 with timing instrumentation. | Emulation only | Experimental measurement build. |
| **USBCTL3 c4 r1** | `experimental/ctl4-r1` | An earlier build of the c4 candidate. | Emulation only | Experimental. |
| **USBCTL3 c4 r2** | `usbctl3-c4-r2` | USBCTL3 candidate. | Emulation only | Rejected in independent review (replies from an earlier USB connection could reach a later one). Superseded by c4 r3. |
| **USBCTL3 c4 r3** | `usbctl3-c4-r3` | Corrected USBCTL3: connection nonce (`HELLO`), connection and release rules. | Emulation only | Accepted as software, in emulation. The base of the Milestone E image; not meant to be flashed on its own. |

## 4. Milestone E: runtime configuration

USB control extended with runtime candidates: the identity and bind behaviour are set from the computer and read back from the firmware. Source: `hopdiag-usb-audit/fw/control5-src`; contract in `milestone-e/RUNTIME_CONFIGURATION_CONTRACT.md`; build steps in `milestone-e/BUILD_AND_VERSIONS.md`.

| Build | Folder | What it is | Status | Note |
|---|---|---|---|---|
| **Milestone E e1 (`fw=p51r2e1`)** | `e1-development` | First runtime-configuration build: a candidate identity, address, hop and bind behaviour set over USB, with a `CFG` readback. | Emulation only | Development build on the rejected c4 r2 base. The host library refuses it. |
| **Milestone E e2 (`fw=p51r2e2`)** | `e2-development` | Runtime configuration rebuilt on c4 r3, adding the computer-initiated bind. | Emulation only | Development build. Differs from e3 in one byte (the name). |
| **Milestone E e3 (`fw=p51r2e3`)** | `e3-final` | The final Milestone E image: ten immutable presets RX00–RX09 plus runtime candidates (identity, address byte, CRC, row, order, hops, A1 count, grid, listen, cold, reconnect), computer-initiated bind of 1–30 s, and verified `CFG` readback. Used with the Experiment Workbench. | Bench-run (exploratory) | Accepted as software, in emulation. Has run on an IRX4 Plus: bound an F-35 from the radio and from the computer, including runtime candidates. No hardware acceptance; not shown on a P-51. |

## Files, sizes, hashes and source commits

`SHA256SUMS.txt` holds the same hashes in `sha256sum -c` format. Each folder also has the build's own provenance record (compiler, board package, source and object hashes).

| Folder | File | Bytes | SHA-256 | Source commit |
|---|---|---:|---|---|
| `1-early-diagnostics/stock-handshake` | `P51_V13_STOCK_HANDSHAKE_AETR.bin` | 60,116 | `ea2547ea0f10b2e1b592fc462b6cb9f80f353adb0a2e0f5ae51d98d7e915efd9` | `V13 6a9cb5a7d3ac3492a857e80bd26a43d5c197c3c3` |
| `1-early-diagnostics/generated` | `P51_V13_GENERATED_AETR.bin` | 59,980 | `1b6247f33858792c5ce8dfe0d2b3aa6e3483d76671f2736548fdbf10869cf769` | `V13 6a9cb5a7d3ac3492a857e80bd26a43d5c197c3c3` |
| `1-early-diagnostics/stock-id` | `P51_V13_STOCK_ID_AETR.bin` | 59,948 | `5c2772aacfa46c056efb48ab847a1181cbd09258b63011028e1c60291a262547` | `V13 6a9cb5a7d3ac3492a857e80bd26a43d5c197c3c3` |
| `1-early-diagnostics/confirm-listen` | `P51_V13_CONFIRM_LISTEN_AETR.bin` | 60,460 | `a3923151175a0ef88b49a191825baf5213284634a98d7063fe6774315afa0b04` | `V13 6a9cb5a7d3ac3492a857e80bd26a43d5c197c3c3` |
| `2-configurable-diagnostic/contributor-kit` | `P51_CONFIGURABLE_AETR.bin` | 61,492 | `a6252868aa24b36f5d4e35a26317af4d441df3edb177a3874127e772a621077d` | `d0cac2a917bc` |
| `2-configurable-diagnostic/bench-only` | `P51_BENCH_ONLY_UNVALIDATED_AETR.bin` | 61,556 | `7298e090a06c41d558d794a89c7d62c8c59335a1ef7671b48a88bb7579118d99` | `80a675fb0492` |
| `2-configurable-diagnostic/option-gate` | `P51_BENCH_OPTION_GATE_UNVALIDATED_AETR.bin` | 61,588 | `0d42c629ed999226335393dc13789b9d7ff7ea05e3b5ef182fea59bff2aa9512` | `35b400c53916` |
| `2-configurable-diagnostic/consolidated` | `P51_BENCH_CONSOLIDATED_UNVALIDATED_AETR.bin` | 63,060 | `6673e126ed3175ab02c5cb82317fc8a7ddda7a2206071983abcf265d5b126df6` | `c060cb7ef036` |
| `2-configurable-diagnostic/consolidated-r2` | `P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin` | 63,060 | `e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4` | `f8055a8eb2b5` |
| `3-usb-control/computer-control-bench` | `P51_COMPUTER_CONTROL_BENCH_UNVALIDATED_AETR.bin` | 66,696 | `769b51ad3050e33961a95fe9152ebd61fd82e4c7d939bc17922f4018f503a4db` | `b57e3c640495` |
| `3-usb-control/usbctl1` | `P51_R2_USBCTL1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin` | 67,716 | `510b8ec18043cf885cc2b214fd402e7f6e239dc70f053851b131fee122d1d1cc` | `a08b0c0905a4` |
| `3-usb-control/tfix1` | `P51_R2_TFIX1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin` | 63,076 | `b3be0d3549e1cc2467e16f4c4c9e8a101b8d378d749ebb320289f8f16557f26b` | `a08b0c0905a4` |
| `3-usb-control/usbctl2-c2` | `P51_R2_USBCTL2_BENCH_ONLY_HW_UNVALIDATED_AETR.bin` | 67,916 | `5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2` | `765e009ac680` |
| `3-usb-control/timing/r2-ti` | `P51_R2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin` | 63,708 | `20f286c9062d6b46bb418aa3704d5b833d6866f4074c8b5e5f1aad7a52fe80f9` | `884eee87b4f7` |
| `3-usb-control/timing/tfix-ti` | `P51_R2_TFIX1_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin` | 63,708 | `7a81a75e2d597a916eba26e99acbf7fb8b2278d01cf67e9c56dc03d3ff26c7d0` | `884eee87b4f7` |
| `3-usb-control/timing/ctl-ti` | `P51_R2_USBCTL2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin` | 68,564 | `3ab1641f99bcbfee22146f7d73ec077ef14c0c9793fdbeb208f9d63a93fa0fdd` | `884eee87b4f7` |
| `3-usb-control/experimental/ctl3x` | `P51_R2_USBCTL3X_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin` | 68,332 | `273095974b1c34f226249f9e29d2d125507ee283d349cdf793c1e8fba0071638` | `1941df03ee51` |
| `3-usb-control/experimental/ctl3x-r4` | `P51_R2_USBCTL3X_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin` | 68,412 | `8ee0df3568e75436421821a7593ab8c24836327817848ff6b70f71ceaa6a4aed` | `25c08c94c4de` |
| `3-usb-control/experimental/ctl3x-r4-ti` | `P51_R2_USBCTL3X_TI1_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin` | 69,052 | `cea5b8923a45df0f9188fec3f9acfbf96f9d9d31972bc903186f4ed9876f323d` | `1a86e5c6bbd5` |
| `3-usb-control/experimental/ctl3x-r5` | `P51_R2_USBCTL3X_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin` | 68,524 | `84c3d567d5f2d65d088265ed045e1ee43cff72261e61a378a21ba8dcd468b55d` | `0a21548b33fe` |
| `3-usb-control/experimental/ctl3x-r5-ti` | `P51_R2_USBCTL3X_TI1_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin` | 69,148 | `3ac65b877eb4aedf0d34a6434e7aabbbc7d7518329246aa8b528fcac67083348` | `0a21548b33fe` |
| `3-usb-control/experimental/ctl4-r1` | `P51_R2_USBCTL3_C4_CANDIDATE_HW_UNVALIDATED_AETR.bin` | 68,948 | `23c1b0783ffb5ac160a08761ea53df2f0e4f77dc50005b893ec45cad6ae2b3de` | `df0ceca247f8` |
| `3-usb-control/usbctl3-c4-r2` | `P51_R2_USBCTL3_C4_CANDIDATE_HW_UNVALIDATED_AETR.bin` | 68,964 | `1fa0363e06946a96c6a09a2798ee4c207bab3c8e5eb6c93fee81717f3007af8a` | `1dd2fd352596` |
| `3-usb-control/usbctl3-c4-r3` | `P51_R2_USBCTL3_C4R3_CANDIDATE_HW_UNVALIDATED_AETR.bin` | 69,540 | `90b2833a66e8a3131566245d5226a10b68e9063f051e7e2e5fb2d3bebe1b5273` | `d9f71ef428e9` |
| `4-milestone-e/e1-development` | `P51_R2_E1_DEVELOPMENT_HW_UNVALIDATED_AETR.bin` | 72,164 | `8b97eecd46dabc73df4370502408abcad891c3ef7a1a5c02e0705fcb30efdebe` | `4fd3be286259` |
| `4-milestone-e/e2-development` | `P51_R2_E2_DEVELOPMENT_HW_UNVALIDATED_AETR.bin` | 73,228 | `206e152865d86eaf616546289e7613d4d8f56a277f575430aabec4a5e5bd5fe4` | `5fdfedc59a3f` |
| `4-milestone-e/e3-final` | `P51_R2_E3_SUBMITTED_HW_UNVALIDATED_AETR.bin` | 73,228 | `22e04745d1647f73c186cbda8ecd6a1efb98f66b64516ce9b9c463ad868cecd0` | `e43b5d816380` |

Source commits are in this repository, on its development branches, and can be fetched by hash (`git fetch origin <commit>`). For the four early diagnostics, `V13 6a9cb5a7…` is the base commit in `avgbob/DIY-Multiprotocol-TX-Module`.

One change from the originals: in the four early `build.json` records, the local board-package path was replaced by the package name and version. The images are untouched.

## Toolchain

xPack GNU Arm Embedded GCC 8.3.1-1.4 and the Multi 4-in-1 STM32F1 board package 1.3.1. The builds from the consolidated R2 onward are reproducible: the same source and toolchain give the same bytes.

## Licence and source

These images are derived from the [DIY MultiProtocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module) firmware, copyright Pascal Langer and contributors, and are distributed under the GNU General Public License, version 3 or later ([`LICENSE`](../LICENSE), [`NOTICE.md`](../NOTICE.md)). The corresponding source for every image is public at the commits listed above.
