# Computer-control recovery checkpoint

Baseline: P51 R2 source `p51-v13/buildsrc/Multiprotocol/`, image `p51-v13/consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin` (63,060 bytes, SHA-256 `e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4`). This image remains unchanged.

| Existing part | Source | Reuse decision |
|---|---|---|
| Host command framing, retries, duplicate sequence logic | `hopdiag/3.4.1/tools/hopdiag_host/hdlab.py:95-156` | Reuse protocol concepts; adapt host link to GUI. Acknowledgment must be followed by configuration readback. |
| Firmware bounded RX parser and nonblocking TX ring | `hopdiag/3.4.1/Multiprotocol/SGF22_nrf24l01.ino:78-109` | Extract the bounded command primitive; do not copy the F35 experimental state machine. |
| Firmware command grammar and ACK | `hopdiag/3.4.1/Multiprotocol/F35_hopdiag_core.h:1142-1290` | Reuse checksum, sequencing and ACK conventions; P51 has different state and safety requirements. |
| Automated host experiments | `hopdiag/3.4.1/tools/hopdiag_host/hdlab.py`, `hdadaptive.py`, `hdconsole.py` | Reuse sequence orchestration and append-only journal patterns after capability negotiation. |
| R2 nonblocking CDC output | `p51-v13/buildsrc/Multiprotocol/SGF22_nrf24l01.ino:167-338` | Preserve; add input processing only under a build flag and explicit mode. |
| R2 scheduler service budget | `p51-v13/buildsrc/Multiprotocol/Multiprotocol.ino:802-812` | The existing two guarded service calls are the only candidate USB work slots. Any parser work requires an independent execution bound and callback-lateness test. |
| R2 option path | `Multiprotocol.ino:1453`, `SGF22_nrf24l01.ino:98-99` | Option 1 disables logging. Using another Option to enter control would couple control mode to EdgeTX and interfere with the stated aim; use an explicit USB entry command. |
| R2 source/build fidelity | `p51-v13/consolidated-build-r2/BUILD_FIDELITY_AUDIT.md` | Build only from faithful `buildsrc` translation unit; verify the resulting firmware's SGF22 protocol-table entry. |

Safety decisions before implementation: normal mode must leave existing globals, parser and RF transitions untouched. Computer mode must begin RF-inhibited, only accept a short allowlist, report EdgeTX-requested and effective settings separately, and release ownership on watchdog expiry. No command may be treated as successful on ACK alone. The first experimental scope is RX, Option, bind start/stop, readback, reset and emergency stop.

Open source questions: exactly where a USB parser can run without increasing RF callback lateness; whether the existing build environment and pinned board objects are accessible here; and the precise radio-off transition that is safe while preserving normal-mode behavior. No firmware change has been made at this checkpoint.
