# P-51 with Stunt, light, trims and Hover: one short check

> **Take the propeller off, and don't fly with it.** This version, 1.3.4.94, has only run in an emulator. The version before it, 1.3.4.93, passed its test on a real plane on the bench, except for the Hover zone below.
> **The motor can start by itself:** a stunt speeds it up, and if the radio is switched off and on while the plane is connected and the throttle is up, the motor runs again at once. Pull the throttle all the way down before you switch the radio on.
> **Channels 10, 11 and 12 must be in the middle or empty.** At either end the plane gets a full trim.

## Ready to flash, nothing to compile

| File | What it is for |
| --- | --- |
| **[P51_CLEAN_13494_AETR.bin](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51_CLEAN_13494_AETR.bin)** (117,668 bytes) | **The firmware to check.** Copy it to the radio's SD card and flash it as it is |
| [P51_FUNCTIONS_13493_AETR.bin](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51_FUNCTIONS_13493_AETR.bin) (118,592 bytes) | The way back: the version before |
| [TEST-SHEET.txt](TEST-SHEET.txt) | Four short checks, 5 minutes. **Read it first** |

You need no compiler and no other program. The [zip](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51-clean-test-13494.zip) holds the same files and the source code. The source is there because the license asks for it; **you don't need it for the test.**

SHA-256 of the firmware to test:

```
3f83b1a26baffdbcd008848e847da0b7d4fa24a0265736358d650dac1bdeea3e
```

## What is new

- **Tidied up and smaller:** same functions, and in an emulator the same packets as 1.3.4.93 apart from Hover below. TQly and RQly are gone. The plane sends no signal strength, and RSSI is always 100.
- **Hover:** the plane ends Hover when aileron, elevator or rudder passes 39 to 40 %. If a stick stops right there, the module can't know whether Hover is still on. Then channel 6 back does nothing, and each change to high switches Hover over, until a stick goes past half. In 1.3.4.93 that zone went from 36 to 42 %, now from about 38 to 41 %.

| Channel | Function |
| --- | --- |
| 1 to 5 | Aileron, elevator, throttle, rudder, flight mode |
| **6** | **Hover.** To high: on. To low: off. Aileron, elevator or rudder past 39 %, or zero throttle, ends it too. Use a switch that stays where you put it |
| **7** | **Stunt.** Switching to high starts it, once more cancels it. It ends by itself after 4 seconds, or about 0.4 seconds after aileron or elevator passes 40 %. It doesn't start with the throttle at its lowest |
| **8** | **Light.** High is off |
| 9 | Nothing |
| **10, 11, 12** | **Trims:** aileron, elevator, rudder. The middle is neutral |

## Stunt and a stick direction

Start Stunt on channel 7, then push aileron or elevator past 40 % within 4 seconds. The rudder doesn't end the waiting time. Elevator forward does nothing but ends it. With both sticks towards a corner, the axis that passes 40 % first decides.

| Stick during Stunt | 6G | 3G | Manual |
| --- | --- | --- | --- |
| Aileron right or left | roll | nothing | nothing |
| Elevator back | loop | nothing | nothing |
| Elevator forward | nothing | nothing | nothing |

Seen on a real plane on the bench with 1.3.4.90, propeller off, as its owner reported it. With the plane's own transmitter the same person noted "something else" for aileron right in 3G.

## What has been checked

- **On a real plane, with 1.3.4.93, propeller off, reported in words:** Hover, Stunt during Hover, 30 seconds with the radio off (connected again in 2 seconds, motor off), range (312 paces at full power, 120 steps in range mode), surface directions as with the plane's own transmitter, full throttle, 45 minutes on one battery.
- **In an emulator only, with this version:** everything.
- **Never seen:** the plane's low battery warning. **Never flown** with any of these versions.
- **Not included:** throttle trim up, and holding both sticks down and outwards, because it isn't known what they do.

The type F35 in this file is a shorter version too, and hasn't been tried on a plane. The source of `P51_FUNCTIONS_13493_AETR.bin` is in [its own zip](P51-functions-test-13493.zip), together with the long test sheet. `P51_FUNCTIONS_13492_AETR.bin` is older and has a Hover fault; don't use it. Checksums are in [SHA256SUMS.txt](SHA256SUMS.txt).

## License

A changed version of the [DIY Multiprotocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module) firmware, copyright Pascal Langer and contributors. GNU General Public License, version 3 or later ([`LICENSE`](../../../LICENSE), [`NOTICE.md`](../../../NOTICE.md)). No warranty.
