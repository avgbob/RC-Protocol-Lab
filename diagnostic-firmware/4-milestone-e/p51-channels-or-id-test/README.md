# P-51 test image: is it the channels or the ID? (`fw=p51r2t3`)

A contributor reported on 24 December 2026 that a P-51 bound to the [e3 image](../e3-channel-orders) on receiver number 1, with working controls, and not on 5. Those two differ in both ID and radio channels. This image keeps receiver numbers 0 to 9 of e3 and adds three combinations that separate the two.

| RX | ID | Channels |
|---|---|---|
| 1 | `09 00 13` | 21, 52, 36, 68 |
| 5 | `41 00 0F` | 12, 42, 27, 57 |
| **10** | `09 00 0B` | 12, 42, 27, 57 (those of RX 5) |
| **11** | `41 00 17` | 21, 52, 36, 68 (those of RX 1) |
| **12** | `41 00 0F` | 21, 52, 36, 68 (RX 5's ID on RX 1's channels) |

**Download:** `P51_T3_CHANNELS_OR_ID_AETR.bin`, 73,260 bytes, SHA-256 `7bef71cc8f9d129ecedad2bd6ec1abbdcfb819b45313ddcf9b31115b9fc26f44`.

## Before you flash it

- **Bench test build, not a flight release. It has only been tested in emulation, never on a real module.**
- For the iRangeX IRX4 Plus and other MULTI-Module STM32F103CB boards with the standard bootloader. AETR channel order. Radio: external module MULTI, protocol SGF22 (97), subtype F35 (5).
- Take the propeller off and keep the stock transmitter off. Keep your current module firmware on the SD card so you can go back.
- A bind can overwrite the ID stored in the aircraft. The stock transmitter may then have to be bound again.

## Test

After switching the radio on, wait about 40 seconds: without a computer on its USB port the module starts slowly. Switch the aircraft off and on before each bind, and give each bind up to 30 seconds.

1. RX 1: bind. It should work.
2. Still on RX 1, switch only the aircraft off and on, without Bind. Does it reconnect?
3. RX 11: bind.
4. RX 10: bind.
5. RX 1: bind again, to check that it still works.
6. Optional: RX 12: bind.

Note for each bind whether the radio left bind mode by itself, whether the controls moved, whether telemetry (RSSI) appeared, and what the aircraft's light did. The module ends bind mode by itself only after the aircraft has answered the bind call. RSSI is a fixed value here: it shows that the aircraft answers, not how strong the signal is.

| RX 11 | RX 10 | RX 12 | Reading |
|---|---|---|---|
| binds | fails | binds | It listens on the stock four channels, whatever the ID |
| binds | fails | fails | It refuses IDs that belong to other channels |
| fails | binds | fails | The start of the ID decides |
| binds | binds | fails | Only `41 00 0F` is the problem |
| fails | fails | | Both matter, or an attempt went wrong: check that RX 1 still binds |

## Source and checks

- `build.py` makes the image from the e3 source, commit [`e43b5d81`](https://github.com/avgbob/RC-Protocol-Lab/tree/e43b5d81638025602a57501a5a5345d1e4620427/hopdiag-usb-audit/fw/control5-src), with the pinned e3 toolchain. The only changes are the three receiver numbers and the firmware name. `BENCH_PROVENANCE.json` records the build.
- `check.py` passes on the compiled image, in emulation: receiver numbers 0 to 9 send exactly what e3 sends, and 10 to 12 bind like RX 1 with the IDs and channels above.

Derived from the [DIY MultiProtocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module) firmware, copyright Pascal Langer and contributors. GNU General Public License, version 3 or later ([`LICENSE`](../../../LICENSE), [`NOTICE.md`](../../../NOTICE.md)). No warranty.
