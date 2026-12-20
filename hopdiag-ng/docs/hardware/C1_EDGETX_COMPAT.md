# C1 module-bay compatibility: hdng-rx 0.3.0 for EdgeTX "Flash external Multi"

Status: **source `302edf29`; reproducible Windows build by Codex at `18c6c974`: 27,112 bytes, SHA-256 `1a718d16…c72c`,
footer `multi-x00001bfd-00030000` (C1 build milestone complete). Not hardware-validated.**
Compatibility reference: **EdgeTX 2.11.4** (tag `v2.11.4`, commit `10270ad`). Radio: FrSky Taranis Q X7. Module:
iRangeX IRX4 Plus (STM32F103CB, MULTI STM32 bootloader).

The 0.2.1 baseline stays as it is: reproducible image `05b46c39…` (25,960 bytes, Codex `973a53a`). It is preserved
for the USB route and as the regression reference.

## 1. What EdgeTX 2.11.4 requires (from its source)

`radio/src/io/multi_firmware_update.cpp/.h`:

| Requirement | EdgeTX behaviour |
|---|---|
| Signature | Reads the last 24 bytes of the file: `multi-x<flags>-<version>`. A file without one is refused before anything is written. |
| External-module rule | `isMultiExternalFirmware()`: (telemetry inversion OR STM32) AND bootloader support (0x80) AND CHECK_FOR_BOOTLOADER (0x100) AND MULTI_TELEMETRY (0x800). |
| Reset into the bootloader | Cuts module power for 3 s, powers it, then sends STK500 `GET_SYNC` (0x30 0x20) at 57600 baud for up to 5 s. |
| Programming | STK500 page writes, starting at word address 0x1000 (byte 0x2000), page 256 bytes, to the module's bootloader. |
| Status telemetry | `telemetry/multi.cpp` `processMultiStatusPacket`: `M P 0x01 <len>` with flags, version, channel order, protocol fields. |

The same rule is in EdgeTX main at `bb370ce` (18 Dec 2026).

## 2. Audit of the existing firmware (`tools/edgetx_multi_check.py`)

| Image | Signature | EdgeTX external |
|---|---|---|
| hdng-rx 0.2.1 `05b46c39…` | none | **refused** |
| HOPDIAG 3.4.1 USB `b543dba4…` | `multi-x00001b81-01030477`: STM32, bootloader, CHECK_FOR_BOOTLOADER, INVERT_TELEMETRY, MULTI_TELEMETRY, DEBUG_SERIAL | accepted |
| F35 V11 `c47958a6…` | `multi-x00000b81-01030477`: as above without DEBUG_SERIAL | accepted |

HOPDIAG 3.4.1 shows that MULTI's module-bay functions and native USB coexist on this module. It transmits, so it is
not a receive-only candidate.

## 3. Architecture decision

**Chosen:** keep the hdng-rx receive core (`hdrx.c`, unchanged apart from the version string) and add, in the board
layer `irx4_rx.ino`, MULTI-Module's own code for the three declared capabilities:

| Flag | Capability implemented | MULTI source reused |
|---|---|---|
| bootloader support (0x80) | linked above the MULTI STM32 bootloader (board `MULTI_STM32_WITH_BOOT`, `bootloader_20.ld`, 0x08002000), as before | board core |
| CHECK_FOR_BOOTLOADER (0x100) | at start-up the module-bay serial input (USART2, PA3) is read at 57600 8N1. 0x30 0x20 with no other traffic → radio chips to idle, `nvic_sys_reset()` into the bootloader. More than 4 bytes in a burst is normal radio traffic: switch to 100000 8E2 for the rest of the power cycle. As in MultiProtocol the check ends at the first radio traffic, so a radio-menu update needs the radio's power cut to reset the module: **unplug USB before Flash ext. Multi** (C1-02, option b; no unproven re-arm added). | `pollBoot()`, `Mprotocol_serial_init()` |
| INVERT_TELEMETRY (0x200) | inverters TX_INV (PB3) and RX_INV (PB1) on at start-up; the radio's polarity request (frame byte 26 bit 3) honoured | `Pins.h`, `update_serial_data()` |
| MULTI_TELEMETRY (0x800) | while the radio sends frames for a protocol: a 24-byte MULTI status frame every 500 ms on USART3 (PB10). Flags: input signal and serial mode. **The "valid protocol" flag is never set.** Version 0.3.0.0; no channel order; empty protocol fields. EdgeTX therefore shows the module with an invalid protocol. | `multi_send_status()` |
| DEBUG_SERIAL (0x1000) | host link on the native USB port (unchanged) | — |

The signature is appended by `tools/build_irx4_candidate.py --edgetx`. It uses the board core's `do_version`
algorithm on the `firmwareFlag_` markers that survive preprocessing of this source: each marker is defined only next
to the capability above. Channel order: none declared (code 31, as `do_version` writes without a marker). EdgeTX 2.11.4 does not read the
channel-order bits (`readV2Signature`); declaring AETR would state a channel mapping this firmware does not have, so
`inspect_irx4_image.py` treats 31 as "not declared" instead of unknown (C1-03). Version:
`HDRX_VERSION` 0.3.0. The core's own `do_version` hook stays disabled because it expects a `Multiprotocol.h` version
header.

**Not chosen:** a receive-only build of MultiProtocol itself. Its main loop, protocol table and radio-selected
protocol start are built around transmitting protocols. Removing every one, and showing that no path can enable a
transmitter, would be a larger audit than reusing the two small, self-contained management functions.

**RF safety:**
- The board layer never touches SPI or the radio chips, except `hdrx_init()` (all chips to idle, through the guard)
  immediately before the bootloader reset.
- The radio's channel frames are parsed only for input presence, protocol number (for the status) and the polarity bit.
- No radio frame reaches `hdrx.c`. USB command handling is unchanged.

## 3a. C1-01 (Grok `63b3a36`): USART interrupt handlers (fixed in source; candidate `18c6c974` withdrawn)

**The defect:**
- The pinned core `multi4in1:STM32F1@1.3.1` comments out `__irq_usart2` and `__irq_usart3` (`usart_f1.c`), so both are
  weak aliases of `__default_handler`, which never returns. Confirmed in the 0.3.0 ELF:
  `W __irq_usart2 = W __irq_usart3 = __default_handler`.
- `HardwareSerial::begin()` → `usart_enable()` sets RXNEIE, and `usart_init()` enables the NVIC line.
- The 302edf29 / 18c6c974 image would therefore hang on the first module-bay byte: no USB, no telemetry, no bootloader
  check. **Do not flash 18c6c974.**

**The fix** follows MultiProtocol's own STM32 serial handling:
- `usart_init` / `usart_config_gpios_async` / `usart_set_baud_rate` / `usart_enable`, then transmit disabled on
  USART2.
- Boot check by status-register polling with RXNEIE and the NVIC line off (`pollBoot`, STM32 branch).
- Normal mode: this file's own `__irq_usart2` (error-flag check as `Multiprotocol.ino`'s handler) fills a 64-byte ring.
- USART3 is transmit-only: no interrupt, NVIC line off, one byte per TXE poll (no blocking in `loop()`).
- A defensive `__irq_usart3` is defined too.

Linux compile check: both vectors are now strong symbols (`T __irq_usart2`, `T __irq_usart3`), and the application is
27,360 bytes.

## 4. Checks done here (Linux, compile check only; not the reproducible build)

- arduino-cli 0.32.2, core multi4in1:STM32F1 1.3.1: compiles. Application body 27,088 bytes, SHA-256 `91550206…`,
  **identical to Codex's Windows build**. On Linux the core's own footer hook (`pattern.linux`) was not disabled by
  the builder, so a second, version-less footer was added (27,136 bytes). This is a builder issue on Linux only and
  is reported to Codex; the published image is unaffected.
- `tools/edgetx_multi_check.py` on the Linux image: `multi-x00001bfd-00030000`, **ACCEPTED** for an external module.
- `test_irx4_firmware_sim`, `test_irx4_link`, `test_identify`, `test_caps3` and `test_irx4_cyrf_dsmbind` pass.
- Host guided XN297 acquisition unchanged.

## 5. For Codex (Windows build, reproducibility, metadata, focused firmware regression)

- Build from the commit given in the hand-off message:
  `py tools\build_irx4_candidate.py --out <new folder> --edgetx` (Arduino CLI 1.5.1, core 1.3.1).
  Build twice; the images must be identical.
- Verify:
  - signature `multi-x00001bfd-00030000`;
  - `tools/edgetx_multi_check.py` ACCEPTED;
  - base 0x08002000, initial SP, reset vector;
  - the image body differs from 0.2.1 only by the board layer and the version.
- Focused regression:
  - the firmware simulation tests above;
  - a host-side harness of `mm_poll_boot` / `mm_poll_frames` / `mm_status` with stubbed serial. Cases: 0x30 0x20 →
    reset; radio traffic → normal mode, no reset; status bytes byte-exact against `multi_send_status` for an
    unknown protocol; the valid-protocol flag never set;
  - an inspection showing no new SPI/radio access.
- Publish the image, its SHA-256 and a manifest. It stays unsigned-by-us, UNTESTED, not authorised for flashing.

## 6. C1 acceptance (physical, each step authorised by the operator)

1. Flash from the radio's SD card with **Flash ext. Multi** (EdgeTX 2.11.4).
2. The module enumerates on USB. HOPDIAG-NG identifies `hdng-rx=1 fw=0.3.0-candidate … tx=never`.
3. Complete the guided F35 collection:
   - capture-quality checks;
   - control attribution;
   - raw evidence retained;
   - retries;
   - no F35 values in the engine.
4. Restore normal MultiProtocol firmware through the radio menu. Check it: it identifies, and the radio shows the
   module with its normal protocol list.
5. No unintended RF transmission from the module throughout. The receive-only guard counters (`guard=0`) are
   recorded at the start and end.
