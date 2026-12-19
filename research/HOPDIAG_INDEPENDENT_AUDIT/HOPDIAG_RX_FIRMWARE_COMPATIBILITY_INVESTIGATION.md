# HOPDIAG-NG IRX4 RX Firmware Compatibility Investigation

**Scope:** Narrowly bounded, read-only, source- and binary-verified firmware compatibility audit of the HOPDIAG-NG receive-only IRX4 firmware (`hopdiag-ng/firmware/irx4_rx`), tracing the Windows `do_version` post-build failure (`0xffffffff`), comparing build configuration, `multi-x` metadata, and bootloader/recovery behavior against `HOPDIAG341_USB` and upstream MultiProtocol / EdgeTX / Flash Multi tooling.

**Guardrails observed:** Read-only investigation. No repository files modified, no firmware redesigned or flashed, no metadata fabricated, no compatibility checks bypassed, no RF transmitted.

---

## 1. Executive Summary

| Question | Verified Finding | Evidence Class |
|---|---|---|
| Why did Windows `do_version` fail with `0xffffffff`? | `multi4in1:STM32F1` v1.3.1's Windows `do_version.exe` (`do_version.cpp` L242–248) hard-fails (`return -1` → `0xffffffff`) when `{build.path}\sketch\Multiprotocol.h` does not exist. `irx4_rx` is a standalone sketch with no `Multiprotocol.h`. | **Source-verified** |
| How was `multi-x000000fd-00000000` produced? | Linux `tools/linux64/do_version` (L69–76) silently tolerates a missing `Multiprotocol.h`, leaves version fields blank (`printf "%02d%02d%02d%02d"` → `00000000`), defaults `SIG_CHANNEL_ORDER=11111`, sets `SIG_BOOTLOADER_SUPPORT=1` and `SIG_MULTI_TYPE=01`, and appends `multi-x000000fd-00000000` (24 B) to the 25,024 B body → 25,048 B. | **Source- & binary-verified** |
| Does the unsigned rebuild match the packaged RX body? | **Yes, byte-for-byte.** Packaged file is 25,048 B = 25,024 B body (SHA-256 `69a544bbccc2d0f14d101df2f94c3bb8ab90ae8829b70e05ef5e2aba189877e2`) + 24 B footer `multi-x000000fd-00000000` (full SHA-256 `4287b5e85ae81353ed1dde3c8ca8003049780328fa77f639b4bd020a9a9103e8`). | **Binary-verified** |
| Would EdgeTX `Flash Ext. Multi` accept `multi-x000000fd-00000000`? | **No — and the rejection is legitimate.** EdgeTX `isMultiExternalFirmware()` requires `CHECK_FOR_BOOTLOADER` (`0x100`) and `MULTI_TELEMETRY` (`0x800`). Both are `0` in `0x000000fd`, and `irx4_rx` intentionally implements neither. | **Source-verified** |
| Does `irx4_rx` preserve IRX4 USB bootloader entry & recovery? | **Compiled in, not yet hardware-validated.** Linked at `0x08002000` (`bootloader_20.ld`, preserving the 8 KB `StmMulti4in1.bin` bootloader), with `SP = 0x20005000`, USB CDC `1EAF:0004`, and Maple `rxHook`/`ifaceSetupHook` auto-reset hooks — matching `HOPDIAG341_USB.bin`. | **Source- & binary-verified** (runtime **live-unvalidated**) |
| Highest-value legitimate fix | Build `irx4_rx` cross-platform with `--build-property` disabling the MultiProtocol-only `do_version` hook for USB DFU (`dfu-util` / `maple_upload`), and keep radio-menu flashing explicitly unsupported rather than forging `CHECK_FOR_BOOTLOADER` / `MULTI_TELEMETRY` bits. | **Source-verified** |

---

## 2. Source & Binary Provenance Table

| Repository / Package | Ref / Commit | Paths Inspected |
|---|---|---|
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-ng-irx4-beta` (`fee04ac`; `firmware/irx4_rx/` unchanged from `6d128e8`) | `hopdiag-ng/firmware/irx4_rx/{irx4_rx.ino,hdrx.h,hdrx.c,build_irx4_rx.sh}`, `hopdiag-ng/firmware/irx4_rx/bin/hdng-rx-irx4plus-0.2.0-candidate-UNTESTED.bin{,.sha256}`, `hopdiag-ng/docs/beta/HARDWARE_VALIDATION_CHECKLIST.md` |
| `avgbob/RC-Protocol-Lab` | `main` (`547b668`) | `hopdiag/3.4.1/tools/hopdiag_build/{mkdiag_usb.sh,mkdiag.sh}`, `hopdiag/3.4.1/docs/F35_HOPDIAG/OPERATING.md`, `research/F35_SGF22_FINAL_20261217/firmware/bin/HOPDIAG341_USB.{bin,map.xz}`, `HOPDIAG341.bin`, `research/F35_TIMING_CALIBRATION_20261217/firmware/production_reference/F35_V11_AETR.bin` |
| `pascallanger/DIY-Multiprotocol-TX-Module` | `master` (`a4c78ca`) | `Multiprotocol/Binary_Signature.ino`, `Multiprotocol/Multiprotocol.h`, `Multiprotocol/Multiprotocol.ino`, `Multiprotocol/Validate.h`, `docs/Flash_from_Tx.md` |
| `pascallanger/DIY-Multiprotocol-TX-Module-Boards` | `master` (`b757405`) + `archives/package_multi_4in1_stm32_board_v1.3.1.tar.gz` | `platform.txt`, `boards.txt`, `tools/linux64/do_version`, `source/stm32/tools/win/src/do_version/do_version.cpp`, `variants/generic_stm32f103c/ld/bootloader_20.ld`, `cores/maple/usb_serial.cpp`, `bootloaders/Multi4in1/StmMulti4in1.bin`, `tools/{win,linux64}/{maple_upload,auto_upload}*` |
| `EdgeTX/edgetx` | `main` (fetched 2026-12-19) | `radio/src/io/multi_firmware_update.h`, `radio/src/io/multi_firmware_update.cpp` |
| `benlye/flash-multi` | `master` (shallow clone 2026-12-19) | `src/flash-multi/FileUtils.cs`, `src/flash-multi/FlashMulti.cs`, `doc/New_Bootloader.md` |
| `MikeBland/StmMultiBoot` | `master` (shallow clone 2026-12-19) | `StmBoot.ino` |

---

## 3. Binary Inspection Verification

Direct byte inspection of the packaged RX binary and reference STM32 binaries in `avgbob/RC-Protocol-Lab`:

| Artifact | Total Bytes | Body Bytes | Body SHA-256 | Full SHA-256 | 24-Byte Footer | `vec[0]` SP | `vec[1]` Reset |
|---|---:|---:|---|---|---|---|---|
| `hdng-rx-irx4plus-0.2.0-candidate-UNTESTED.bin` | 25,048 | 25,024 | `69a544bbccc2d0f14d101df2f94c3bb8ab90ae8829b70e05ef5e2aba189877e2` | `4287b5e85ae81353ed1dde3c8ca8003049780328fa77f639b4bd020a9a9103e8` | `multi-x000000fd-00000000` | `0x20005000` | `0x08004401` |
| `HOPDIAG341_USB.bin` | 93,216 | 93,192 | `04b16e0ba2d2f858af63a9497226ea9db784605a0d9d06ba228600d09799dd26` | `b543dba4876fd94242b6e352382b05190e8aac538d8483d682d399a6b4441a19` | `multi-x00001b81-01030477` | `0x20005000` | `0x0800e271` |
| `HOPDIAG341.bin` (non-USB) | 72,412 | 72,388 | `224466f853fe8affb8aa629cc50374d0a54514d45aa6e2c27e2b3936705c6189` | `2fd40349b853a2fba08c07e63f04e099f118b08a5d85f5df2150c17d51aa4e2b` | `multi-x00000b81-01030477` | `0x20005000` | `0x0800b8c1` |
| `F35_V11_AETR.bin` | 117,700 | 117,676 | `7e5592a2d803a1b78fa8445cd604dc53f985731e06f0c799d90461cd32c69577` | `c47958a66827f7354a88a8c58f958809302f42d0460d2cdb738d9bc67eafa14d` | `multi-x00000b81-01030477` | `0x20005000` | `0x0801ae09` |

*(Note: An earlier audit summary cited 25,016 bytes for the packaged RX binary; the actual file on `6d128e8` and `fee04ac` is **25,048 bytes** = 25,024-byte body + 24-byte `multi-x` footer, matching Codex's local 25,024-byte unsigned rebuild with identical SHA-256 `69a544bb...`.)*

---

## 4. Exact Root Cause of Windows `do_version` Failure (`0xffffffff`)

### 4.1 Post-build hook invocation (`platform.txt`)
In `multi4in1:STM32F1` v1.3.1 (`platform.txt` L107–110), every compilation invokes `do_version` unconditionally after `arm-none-eabi-objcopy`:

- **Windows (L107):** `"{runtime.platform.path}/tools/win/do_version" "{build.path}" "{build.project_name}" "{build.source.path}" {build.board}`
- **Linux64 (L109):** `"{runtime.platform.path}/tools/linux64/do_version" "{build.path}" "{build.project_name}" "{build.source.path}" {build.board}`

For `multistm32f103cb` (`boards.txt` L37), `{build.board}` is `MULTI_STM32_WITH_BOOT=131`.

### 4.2 Why Windows `do_version.exe` exits with `0xffffffff` (`-1`)
In `source/stm32/tools/win/src/do_version/do_version.cpp` (commit `b757405`):

1. **Primary failure (L242–248):**
   ```cpp
   string versionPath = buildPath + "\sketch\Multiprotocol.h";
   if (!filesystem::exists(versionPath)) {
       fprintf(stdout, "ERROR: %s does not exist
", versionPath.c_str());
       return -1;
   }
   ```
   Because `hopdiag-ng/firmware/irx4_rx/` contains only `irx4_rx.ino`, `hdrx.c`, and `hdrx.h` (no `Multiprotocol.h`), `do_version.exe` immediately prints the error to `stdout` and returns `-1`, which Windows reports as exit status `0xffffffff`.
2. **Secondary hard requirement (L250–255):**
   `do_version.cpp` also returns `-1` if `{build.path}\preproc\ctags_target_for_gcc_minus_e.cpp` does not exist.
3. **Latent bit-shift bug in Windows `do_version.cpp` (L272–306):**
   Even if a dummy `Multiprotocol.h` were present without a `firmwareFlag_ChannelOrder_*` declaration, `ChannelOrderToBits("")` returns `""` (empty string, 0 bits) rather than `"11111"` (5 bits). Concatenating it at L306 produces a bitstring 5 bits too short, right-shifting `BootloaderSupport` and every higher flag bit by 5 positions and corrupting the bitmask.

### 4.3 Why Linux `tools/linux64/do_version` succeeded and emitted `multi-x000000fd-00000000`
In `tools/linux64/do_version` (bash):
- **L69–76:** `if [ -e "$BUILD_PATH/sketch/Multiprotocol.h" ]; then ... else MULTI_VERSION= ; fi` — **does not exit on missing `Multiprotocol.h`**.
- **L154:** `printf "%02d%02d%02d%02d" $MAJOR_VERSION $MINOR_VERSION $REVISION_VERSION $PATCH_VERSION` expands four empty variables into `00000000`.
- **L85:** `SIG_CHANNEL_ORDER` defaults to `11111`. All `grep -q firmwareFlag_* $PREPROC_PATH` checks fail silently (no `Binary_Signature.ino` flags in `irx4_rx`), leaving `SIG_BOOTLOADER_SUPPORT=1` (from `MULTI_STM32_WITH_BOOT=131`) and `SIG_MULTI_TYPE=01` (STM32).
- **L145–146:** Concatenated bitstring `000_0_0_0_0_0_1_11111_01` = `0x000000fd`.
- **L161–165:** Appends `multi-x000000fd-00000000` to `irx4_rx.ino.bin`.

Thus, the packaged Linux build (`build_irx4_rx.sh`) produced a valid 25,024-byte STM32 image followed by an accidental fallback footer that Windows `do_version.exe` refuses to generate.

---

## 5. Bit-by-Bit Metadata Comparison & Tooling Validation

### 5.1 Signature Bitfield Decode (`Multiprotocol/Binary_Signature.ino`, `a4c78ca`)

Signature format (24 ASCII bytes): `multi-x<8-hex-flags>-<8-digit-version>`.

| Bit(s) | Mask | Field | `RX` (`0x000000fd`) | `HOPDIAG341_USB` (`0x00001b81`) | `HOPDIAG341` / `V11` (`0x00000b81`) | Meaning |
|---|---|---|---|---|---|---|
| 0–1 | `0x0003` | Module Type | `01` (1 = STM32) | `01` (1 = STM32) | `01` (1 = STM32) | STM32F103 target |
| 2–6 | `0x007C` (`>>2`) | Channel Order | `11111` (31 = **Unknown**) | `00000` (0 = **AETR**) | `00000` (0 = **AETR**) | 0–23 map to AETR..RTEA; 31 = unset |
| 7 | `0x0080` | Bootloader Support | `1` | `1` | `1` | Built for `0x08002000` bootloader |
| 8 | `0x0100` | `CHECK_FOR_BOOTLOADER` | **`0`** | **`1`** | **`1`** | Firmware implements USART2 `pollBoot()` |
| 9 | `0x0200` | `INVERT_TELEMETRY` | **`0`** | **`1`** | **`1`** | Inverted telemetry enabled |
| 10 | `0x0400` | `MULTI_STATUS` | `0` | `0` | `0` | erSkyTX telemetry |
| 11 | `0x0800` | `MULTI_TELEMETRY` | **`0`** | **`1`** | **`1`** | OpenTX / EdgeTX telemetry |
| 12 | `0x1000` | `DEBUG_SERIAL` | `0` | **`1`** | `0` | Native USB / serial debug active |
| 13–15 | `0xE000` (`>>13`) | Module Sub-Type | `000` (0 = STM32F103CB) | `000` (0 = STM32F103CB) | `000` (0 = STM32F103CB) | 0=128KB CB, 1=64KB C8, 2=5in1 |
| Version | 8 digits | `MMmmrrpp` | `00000000` (0.0.0.0) | `01030477` (1.3.4.77) | `01030477` (1.3.4.77) | Zero-padded `MAJOR.MINOR.REV.PATCH` |

### 5.2 Build Configuration Comparison: `irx4_rx` vs `HOPDIAG341_USB`

| Property | `irx4_rx` (`build_irx4_rx.sh`) | `HOPDIAG341_USB` (`mkdiag_usb.sh`) |
|---|---|---|
| Base codebase | Standalone sketch (`irx4_rx.ino`, `hdrx.c`, `hdrx.h`) | Full `Multiprotocol` sketch + `_MyConfig.h` + `F35_hopdiag_core.h` |
| Board FQBN / target | `multi4in1:STM32F1:multistm32f103cb:debug_option=native` | Same core flags (`-DSERIAL_USB -DARDUINO_MULTI_DEBUG`, `core_usb.a`) |
| Linker script | `variants/generic_stm32f103c/ld/bootloader_20.ld` (`0x08002000`, 120 KB) | `variants/generic_stm32f103c/ld/bootloader_20.ld` (`0x08002000`, 120 KB) |
| Vector table | `VECT_TAB_ADDR=0x8002000` | `VECT_TAB_ADDR=0x8002000` |
| `Multiprotocol.h` / `Binary_Signature.ino` | **Absent** | **Present** (provides `VERSION_*` and `bool firmwareFlag_*`) |
| Post-build `do_version` | Runs via `arduino-cli` hook (fails on Win; fallback on Linux) | Explicitly staged `BP/sketch/Multiprotocol.h` + `preproc/ctags_target_for_gcc_minus_e.cpp` → `linux64/do_version` |
| Radio-bay protocol / `pollBoot()` | **None** (intentionally receive-only USB instrument) | Full MultiProtocol serial + `pollBoot()` + `MULTI_TELEMETRY` |

### 5.3 How Each Flashing Tool Treats `multi-x000000fd-00000000` (Source-Verified)

1. **EdgeTX Radio Menu (`Flash Ext. Multi`)** — `radio/src/io/multi_firmware_update.h` L82–87 & `.cpp` L455–465, L520–526:
   ```cpp
   bool isMultiExternalFirmware() const {
     return ((telemetryInversion || boardType == FIRMWARE_MULTI_STM) &&
             optibootSupport && bootloaderCheck &&
             telemetryType == FIRMWARE_MULTI_TELEM_MULTI_TELEMETRY);
   }
   ```
   - **Result on `0x000000fd`:** **Rejected** with `POPUP_WARNING(STR_NEEDS_FILE, STR_EXT_MULTI_SPEC)` because `bootloaderCheck` (`0x100`) is `false` and `telemetryType` (`0x800`) is `FIRMWARE_MULTI_TELEM_NONE`. (EdgeTX does not inspect channel order or version.)
   - **Engineering verdict:** This rejection is **correct and protective**. `irx4_rx` is not a MultiProtocol radio-bay module; it does not implement `pollBoot()` or `MULTI_TELEMETRY`. Setting `0x100` or `0x800` without implementing them would fabricate metadata and bypass EdgeTX's safety check.
2. **Flash Multi PC Application (USB)** — `benlye/flash-multi` `FlashMulti.cs` L1466–1484 & `FileUtils.cs` L244–340:
   - Parses `multi-x000000fd-00000000` cleanly; logs `0.0.0.0 (STM32F1)`, `STM32F103CB (128KB)`, `Expected Channel Order: Unknown`, `Flash from Radio Enabled: False`, `Bootloader Enabled: True`.
   - For Maple USB flashing, checks `fileSignature != null` and `fileSignature.BootloaderSupport == true` (`0x80`). It does **not** require `CHECK_FOR_BOOTLOADER` or `MULTI_TELEMETRY`.
   - *(Note: Flash Multi refuses files with **no** signature at L1468: "Stop if this is a firmware file without a signature".)*
3. **Direct USB DFU (`dfu-util` / `maple_upload`)** — `tools/{win,linux64}/maple_upload*`:
   - Does not read or require any `multi-x` footer; writes the raw `.bin` starting at `0x08002000` via DFU alt-setting `2` (`1eaf:0003`).

---

## 6. IRX4 Bootloader Entry & Recovery Assessment

### 6.1 Binary & Source Verification of Bootloader Preservation

Direct inspection of `hdng-rx-irx4plus-0.2.0-candidate-UNTESTED.bin` vs `HOPDIAG341_USB.bin` confirms all Maple USB bootloader and vector-table artifacts are present in both:

| Artifact / Mechanism | `RX` Binary (`0.2.0-candidate`) | `HOPDIAG341_USB.bin` | Source Basis |
|---|---|---|---|
| Flash origin `0x08002000` (preserves 8 KB `StmMulti4in1.bin`) | Verified (`VECT_TAB_ADDR` @ `0x2364`, Reset `0x08004401`) | Verified (`VECT_TAB_ADDR` @ `0xc1d4`, Reset `0x0800e271`) | `ld/bootloader_20.ld` (`ORIGIN = 0x08002000`) |
| Initial SP `== 0x20005000` (checked by `StmBoot.ino:executeApp()`) | Verified (`vec[0] = 0x20005000`) | Verified (`vec[0] = 0x20005000`) | `StmMultiBoot/StmBoot.ino` L110 |
| USB CDC descriptor (`1EAF:0004`, `LeafLabs` / `Maple`) | Verified (@ `0x617b`, `0x618b`, `0x619d`) | Verified (@ `0x16907`, `0x16917`, `0x16929`) | `-DSERIAL_USB`, `cores/maple/usb_serial.cpp` |
| `rxHook` (`DTR negedge + "1EAF"` → `nvic_sys_reset()`) | Verified (`STACK_TOP` @ `0x3348`, `EXC_RETURN` @ `0x27b4`, `DEFAULT_CPSR` @ `0x27b0`) | Verified (@ `0xe3f0`, `0xc754`, `0xc750`) | `usb_serial.cpp` L74–75, L294–343 |
| `ifaceSetupHook` (`1200 baud + DTR negedge` → IWDG reset) | Verified (`IWDG_BASE` @ `0x368c`) | Verified (@ `0xe7a0`) | `usb_serial.cpp` L275–278 |
| `nvic_sys_reset()` (`SCB_AIRCR = 0x05FA0004`) | Verified (@ `0x2a50`) | Verified (@ `0xc9f0`) | `cores/maple/libmaple/nvic.c` L97 |
| `pollBoot()` (USART2 runtime `0x30 0x20` STK500 reset) | **Absent (by design)** | Present (`0x080088e4` in `.map.xz`) | `Multiprotocol.ino` L1785–1855 |
| `afio_cfg_debug_ports(AFIO_DEBUG_NONE)` | Present (`irx4_rx.ino` L87; `0x04000000` @ `0x511e`) | Present (`Multiprotocol.ino` L328; @ `0x14902`) | Disables JTAG **and SWD** (`PA13`/`PA14`) after boot |

### 6.2 Recovery Paths & Bricking Risk Assessment

1. **USB DFU auto-reset (Primary — LIVE-UNVALIDATED on `irx4_rx`):**
   `irx4_rx.ino` calls `Serial.begin(115200)` (`USBSerial::begin()`), registering `rxHook` and `ifaceSetupHook`. `loop()` runs `hdrx_poll()` without globally masking USB interrupts (only brief `noInterrupts()` inside `hal_spi_read3w()` during A7105 3-wire reads). Therefore `maple-reset.exe` / `upload-reset` is compiled in identically to `HOPDIAG341_USB`, but remains **live-unvalidated** until tested on an IRX4.
2. **USB cold power-cycle into bootloader (Secondary — high confidence):**
   Flashing via USB DFU (`dfu-util -a 2 -d 1eaf:0003`) writes only `0x08002000+`, leaving `StmMulti4in1.bin` (8,164 B at `0x08000000`) intact. Unplugging and replugging USB re-enters the bootloader before `executeApp()` runs (permanent DFU wait on Sticky DFU bootloader; brief DFU window on Legacy bootloader).
3. **Radio-bay restore of stock MultiProtocol firmware (Secondary — cold power-cycle):**
   When restoring a normal MultiProtocol `.bin` via EdgeTX `Flash Ext. Multi`, EdgeTX powers the external module bay **off for 3 seconds** (`multi_firmware_update.cpp` L555) before re-powering and sending STK500 `0x30 0x20` to `StmMultiBoot` (`StmBoot.ino` `loader(1)` runs before `executeApp()`). Thus, restoring a valid MultiProtocol firmware from the radio menu does **not** depend on `irx4_rx` having `pollBoot()`, provided the radio actually cuts external-bay power.
4. **Hardware recovery (Tertiary — guaranteed):**
   - **FTDI + `BOOT0 = HIGH`:** Always works via STM32 ROM UART bootloader (`stm32flash`), independent of flash contents or `AFIO_DEBUG_NONE`.
   - **ST-Link SWD:** Because `irx4_rx.ino` L87 calls `afio_cfg_debug_ports(AFIO_DEBUG_NONE)` (same as stock MultiProtocol), SWD pins `PA13`/`PA14` are disabled once `setup()` runs; ST-Link recovery requires **Connect-Under-Reset** (holding `NRST` low) or `BOOT0 = HIGH`.
5. **Bricking risk:** **Low (fully recoverable)** via USB DFU (`dfu-util` / `Flash Multi` USB). **Never** flash `irx4_rx` with raw `stm32flash` at `0x08000000` (that would overwrite the 8 KB bootloader).

---

## 7. Legitimate Metadata Requirements & Reproducible Build / Recovery Procedure

### 7.1 Legitimate Metadata Policy (No Fabrication)

- **Do NOT add `CHECK_FOR_BOOTLOADER` (`0x100`) or `MULTI_TELEMETRY` (`0x800`)** to `irx4_rx` metadata. Neither feature exists in `irx4_rx`, and EdgeTX's refusal to flash `irx4_rx` via `Flash Ext. Multi` is the intended safety boundary.
- **Channel order:** `irx4_rx` has no RC channels; `11111` (Unknown) is the only truthful value in the existing 5-bit channel-order field.
- **Two legitimate, reproducible build/flash paths:**
  1. **Path A — Recommended (Cross-Platform USB DFU via `dfu-util` / `maple_upload`, zero `do_version` hook):**
     Pass `--build-property` overrides to `arduino-cli compile` to disable the MultiProtocol-only `do_version` post-build hook on **both Windows and Linux**. Both OSes then produce the **exact same 25,024-byte unsigned binary** (SHA-256 `69a544bbccc2d0f14d101df2f94c3bb8ab90ae8829b70e05ef5e2aba189877e2`), flashed via USB DFU (`maple_upload` / `dfu-util -a 2 -d 1eaf:0003`).
  2. **Path B — Optional (`Flash Multi` PC USB Compatibility):**
     If operators prefer the `Flash Multi` Windows GUI over `dfu-util`, `Flash Multi` requires a 24-byte `multi-x` footer with `ModuleType=STM32` (`0x01`) and `BootloaderSupport=1` (`0x80`). A small, explicit, cross-platform Python post-build step (instead of `do_version.exe`) can append a **strictly truthful** footer: `multi-x000010fd-00020000` (STM32F103CB, Channel Order = Unknown `11111`, `BootloaderSupport=1`, `CHECK_FOR_BOOTLOADER=0`, `MULTI_TELEMETRY=0`, `DEBUG_SERIAL=1` for native USB, version `0.2.0.0` matching `HDRX_VERSION`). This passes `Flash Multi` USB checks while continuing to be **legitimately rejected** by EdgeTX `Flash Ext. Multi`.

### 7.2 Documented Reproducible Build Command (Windows & Linux, Reusing `arduino-cli` + `multi4in1:STM32F1 1.3.1`)

```bash
# Offline compile only — never flashes hardware.
# Produces identical 25,024-byte binary on Windows and Linux by disabling
# the Multiprotocol.h-specific do_version hook in multi4in1:STM32F1 1.3.1.
arduino-cli compile   -b multi4in1:STM32F1:multistm32f103cb:debug_option=native   --build-property "recipe.hooks.objcopy.postobjcopy.01.pattern.windows="   --build-property "recipe.hooks.objcopy.postobjcopy.01.pattern.linux="   --build-property "recipe.hooks.objcopy.postobjcopy.01.pattern.linux64="   --build-property "recipe.hooks.objcopy.postobjcopy.01.pattern.macosx="   --build-path <BUILD_DIR>   <SKETCH_DIR>/irx4_rx.ino
```

**Expected output verification (for unchanged `fee04ac` `irx4_rx` source with pinned toolchain):**
- Output file: `<BUILD_DIR>/irx4_rx.ino.bin`
- Size: `25,024` bytes
- SHA-256: `69a544bbccc2d0f14d101df2f94c3bb8ab90ae8829b70e05ef5e2aba189877e2`

### 7.3 Documented Flashing & Recovery Procedure (Operator-Executed Only)

1. **Pre-flash backup:** Keep your known-good flight firmware (e.g., `F35_V11_AETR.bin`, SHA-256 `c47958a6...`) on hand before flashing.
2. **Flash `irx4_rx` over USB only** (do not use EdgeTX `Flash Ext. Multi`):
   - **Via `maple_upload` / `dfu-util` (Path A, 25,024 B):** trigger Maple reset (`maple-reset <PORT> 2000`), then `dfu-util -a 2 -d 1eaf:0003 -D irx4_rx.ino.bin -R`.
   - **Via `Flash Multi` PC USB (Path B, 25,048 B with truthful `multi-x` footer):** select USB Maple device, verify log shows `Bootloader Enabled: True` and `Flash from Radio Enabled: False`, flash over USB.
3. **Restore stock MultiProtocol firmware:**
   - **Primary:** Flash known-good flight `.bin` via USB (`Flash Multi` or `dfu-util -a 2 -d 1eaf:0003`).
   - **Fallback 1 (if USB auto-reset fails):** Unplug USB, start `Flash Multi` / `dfu-util`, replug USB to catch the power-on DFU window (or use EdgeTX `Flash Ext. Multi` with a valid MultiProtocol `.bin`, which cold-power-cycles the bay).
   - **Fallback 2 (hard recovery):** Set `BOOT0 = HIGH`, connect 3.3 V FTDI to USART1, re-flash `StmMulti4in1.bin` at `0x08000000` and flight firmware at `0x08002000` using `stm32flash` (same commands as `tools/win/auto_upload.bat` `:FTDI_FLASH`).

---

## 8. Handoff Note for Claude: Remaining Hardware-Validation Requirements & Smallest Safe Operator Test

### 8.1 Boundary Between Verified and Unverified

- **Proven by source + binary inspection (no further desk work needed):**
  - Windows `do_version` `0xffffffff` root cause (`do_version.cpp` L242–248 missing `Multiprotocol.h`).
  - Linux fallback origin of `multi-x000000fd-00000000` and exact byte equality of the 25,024-byte body.
  - EdgeTX `Flash Ext. Multi` rejection reason (`0x100` + `0x800` required) and why it must **not** be bypassed.
  - Presence of `0x08002000` linker layout, `SP = 0x20005000`, USB CDC `1EAF:0004`, and Maple `rxHook`/`ifaceSetupHook` in the compiled RX binary.
- **Requires physical IRX4 hardware testing (cannot be proven from source):**
  1. **USB enumeration & auto-reset recovery:** Does the flashed IRX4 enumerate as Maple USB CDC (`1EAF:0004`), blink the 2-short-flash/2 s LED pattern, and cleanly re-enter DFU (`1EAF:0003`) via `maple-reset` / `Flash Multi` to restore stock firmware?
  2. **Chip presence & SPI bus:** Do all 4 RF ICs (nRF24L01, CC2500, A7105, CYRF6936) respond to `ID` probe with `AFIO_DEBUG_NONE` and 4.5 MHz SPI2?
  3. **Receive-only RF safety check:** Zero unintended RF emission verified on an independent 2.4 GHz receiver (e.g., ZBDongle-P).
  4. **Actual RX capture fidelity:** CC2500 RSSI survey + antenna switch, A7105 3-wire SPI read (`hal_spi_read3w`), nRF24/XN297 1 Mbps capture, and `micros()` timestamp jitter under USB CDC traffic (existing checklist items `H4`–`H9`).

### 8.2 Smallest Safe Operator-Assisted Test (Stop-Gate Before Full `H4`–`H9` Campaign)

Before running any RF capture tests, execute this **5-minute, zero-RF, reversible bootloader-and-USB smoke test** on the IRX4 Plus (module removed from radio, USB-only, no aircraft powered):

1. **Hash check:** Confirm local binary SHA-256 matches either the packaged 25,048-byte file (`4287b5e8...`) or the unsigned 25,024-byte rebuild (`69a544bb...`).
2. **Flash over USB** using `dfu-util -a 2 -d 1eaf:0003` (or `Flash Multi` over USB for the 25,048-byte file). Record exact tool output.
3. **Verify boot & USB CDC:** Confirm LED blinks two short flashes every 2 seconds, confirm Windows Device Manager shows Maple USB serial COM port (`1EAF:0004`), and send a single read-only `ID` probe via HOPDIAG-NG ("Test this port") to record whether all 4 chips report `yes`.
4. **Immediately test USB bootloader re-entry & restore:** Reflash known-good flight firmware (`F35_V11_AETR.bin`) over USB **without** using `BOOT0`/FTDI, and confirm the radio recognizes the module again.

**Pass criterion:** USB enumeration, `ID` response, and clean USB-only restore to stock firmware all succeed. Only after this stop-gate passes should the remaining `H5`–`H9` RF receive checks be run.
