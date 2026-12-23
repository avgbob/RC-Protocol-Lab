# P-51 firmware e3 (`fw=p51r2e3`) in AETR, TAER and RETA

The final Milestone E image, built in the three channel orders of the earlier SAYZON F-35 releases. Pick the file that matches the channel order set on your radio. Only the order of the first four channels differs between the files.

| File | Channels 1 to 4 | Bytes | SHA-256 |
|---|---|---:|---|
| `P51_E3_AETR.bin` | aileron, elevator, throttle, rudder | 73,228 | `22e04745d1647f73c186cbda8ecd6a1efb98f66b64516ce9b9c463ad868cecd0` |
| `P51_E3_TAER.bin` | throttle, aileron, elevator, rudder | 73,244 | `73696e2b24ef3d5c7c3ee69edcee718e24ffe50f6593ae64d181d51f6a730611` |
| `P51_E3_RETA.bin` | rudder, elevator, throttle, aileron | 73,244 | `4c372940fc6cf64bc9ae8e87f8f9776e19bf6059e6c01d8990474f4712e7849f` |

`P51_E3_AETR.bin` is byte for byte the image in [`../e3-final`](../e3-final).

## Read this first

- **This is a research build, not a flight release.** It has not been shown to bind or control a P-51.
- **A wrong channel order puts the throttle on another stick.** With the propeller removed or the motors disconnected, check on the radio's channel monitor and on the aircraft that each stick does what it should before anything else.
- **It transmits** on 2.4 GHz as soon as the radio enables the module. Use it on a bench, with an aircraft you own, and keep the stock transmitter off.
- **A bind can overwrite the identity stored in the aircraft.** The stock transmitter may then have to be bound again.
- Keep a known-good module firmware on the SD card so you can go back.

## What has been tested

| | AETR | TAER | RETA |
|---|---|---|---|
| Firmware tests on the compiled image, in emulation | passed | passed | passed |
| Sticks in the right place, throttle lowest at start, in emulation | passed | passed | passed |
| Run on a real module (iRangeX IRX4 Plus) | yes | **no** | **no** |
| Bound to an F-35 on the bench | yes | **no** | **no** |
| Bound to a P-51 | **not shown** | **no** | **no** |
| Flown | **no record** | **no** | **no** |

The stick check sends channel frames through the compiled serial and F35 code and reads the flight packet back. It covers 217 stick positions for each file. It is not a radio or hardware test.

## Module and radio setup

- **Module:** iRangeX IRX4 Plus and other MULTI-Module STM32F103CB boards with the standard bootloader. These files are for the module, not for the radio itself.
- **Radio:** external module MULTI, protocol SGF22 (97), subtype F35 (5). The receiver number selects a preset, see [the presets](../../README.md#the-presets).
- **Slow start without a computer:** if no computer opens the module's USB port, the module waits about 30 seconds after power-on, with its LED blinking, before it starts.

## Source and rebuild

- Source: commit [`e43b5d81`](https://github.com/avgbob/RC-Protocol-Lab/tree/e43b5d81638025602a57501a5a5345d1e4620427/hopdiag-usb-audit/fw/control5-src) of this repository, `hopdiag-usb-audit/fw/control5-src`.
- For TAER and RETA, one line of `_Config.h` changes (`#define AETR`), and the channel-order field of the MULTI signature at the end of the file is set to match.
- `build_channel_orders.py` makes the three files with the pinned toolchain: xPack GNU Arm Embedded GCC 8.3.1-1.4 and the Multi 4-in-1 STM32F1 board package 1.3.1. `BUILD_*.json` records each build.
- `check_channel_orders.py` is the stick check. The firmware tests are `milestone-e/tests/test_milestone_e.py` at commit [`c9e341a6`](https://github.com/avgbob/RC-Protocol-Lab/tree/c9e341a67a8a6832c2eb080fbc1dca060c267aef/milestone-e/tests).

Derived from the [DIY MultiProtocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module) firmware, copyright Pascal Langer and contributors. GNU General Public License, version 3 or later ([`LICENSE`](../../../LICENSE), [`NOTICE.md`](../../../NOTICE.md)). No warranty.
