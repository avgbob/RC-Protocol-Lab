# P51 computer-control bench image

**Bench-only, unvalidated. Do not flash until source and hardware timing review.**

- Image: `P51_COMPUTER_CONTROL_BENCH_UNVALIDATED_AETR.bin`
- Size: 66,696 bytes; SHA-256: `769b51ad3050e33961a95fe9152ebd61fd82e4c7d939bc17922f4018f503a4db`
- Source: commit `b57e3c640495b424cceebf375f36de9525193dee`, `p51-v13/buildsrc/Multiprotocol/`
- Pinned compiler: xPack arm-none-eabi-g++ 8.3.1; STM32F1 board package 1.3.1; pinned board objects and exact inputs in `BENCH_PROVENANCE.json`.
- Two clean builds produced identical images. Building the same source with `P51_CONTROL_USB` disabled produced the original R2 image byte-for-byte (`e41004b8…`, 63,060 bytes).
- Flash layout limit: 120,808 bytes with the pinned bootloader linker script. The image includes the 24-byte MULTI signature and fits by 54,112 bytes.

`build.log`, `firmware.map`, `BENCH_PROVENANCE.json`, and `SHA256SUMS.txt` preserve the build. The image has passed compilation and offline parser tests only. In particular, the 500 µs USB service bound, actual RF-off transition, watchdog timing, and normal-mode timing overhead have **not** been measured on the IRX4 Plus.

Rollback: retain and reflash the preserved `p51-v13/consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin` (SHA-256 `e41004b8…`) using the operator's established IRX4 recovery process. No automatic flashing is provided.
