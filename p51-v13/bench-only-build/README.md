# P51 bench-only diagnostic image

This image is **BENCH-ONLY, UNVALIDATED**. It is separate from the original contributor kit and original diagnostic firmware. No aircraft binding, RF timing, or USB service-time claim follows from the offline build.

* Image: `P51_BENCH_ONLY_UNVALIDATED_AETR.bin`
* Size: 61,556 bytes; configured bootloader image ceiling: 120,808 bytes
* SHA-256: `7298e090a06c41d558d794a89c7d62c8c59335a1ef7671b48a88bb7579118d99`
* MULTI trailer: `multi-x00001b81-01030477`
* Source commit: `80a675fb049231993e3f23b2e5572380907fc97d`
* Build command: `python3 build_bench_linux.py` from `p51-v13`
* Compiler: xPack GNU Arm Embedded GCC 8.3.1 20190703; STM32F1 board package 1.3.1
* Build inputs: current diagnostic source, preserved `build-base` board objects, `bootloader_20.ld`. Exact object and selected source hashes are in `BENCH_PROVENANCE.json`; command lines and compiler output are in `build.log`.

The Linux recipe uses the compile and link flags of the preserved manual build recipe. It appends the 24-byte MULTI signature after `objcopy`, since the original `do_version.exe` is Windows-only. The generated ELF, map, and raw image remain local intermediate files; the named signed binary is the transfer artifact.

Offline checks: stage verifiers 1, 2, 3, 4 and 6 passed; 12 scheduler tests and 10 recorder tests passed. Stage 6 authenticates the untouched original kit and binary separately.

## Hardware timing validation before any contributor use

On an IRX4 Plus bench, measure a GPIO pulse around each `p51_service()` call under quiet USB, saturated host reception, endpoint backpressure, and host disconnection. Record the maximum call duration and RF callback lateness over sustained 3,970 µs operational cycles, including bursts and periodic metrics. The proposed 500 µs per-call bound is **unverified**. Also verify USB bytes actually delivered and queue overflow reports. Do not infer aircraft control from recorder completeness or RF reply counts alone.
