# P-51 with Stunt, light and trims, Hover repaired: bench file

> **Take the propeller off, and don't fly with it.** This version, 1.3.4.92, has only run in an emulator. The version before it, 1.3.4.90, worked on a real plane on the bench, except for Hover.
> **The motor can start by itself:** a stunt speeds it up, and if the radio is switched off and on while the plane is connected and the throttle is up, the motor runs again at once. Pull the throttle all the way down before you switch the radio on.
> **Channels 10, 11 and 12 must be in the middle or empty.** At either end the plane gets a full trim.

## Ready to flash, nothing to compile

| File | What it is for |
| --- | --- |
| **[P51_FUNCTIONS_13492_AETR.bin](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51_FUNCTIONS_13492_AETR.bin)** (118,544 bytes) | **The firmware to test.** Copy it to the radio's SD card and flash it as it is |
| [P51_FUNCTIONS_13490_AETR.bin](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51_FUNCTIONS_13490_AETR.bin) (117,920 bytes) | The way back: the version before, **with the Hover fault below** |
| [TEST-SHEET.txt](TEST-SHEET.txt) | How to flash it, and a short check. About 5 to 10 minutes, plus flashing. **Read it first** |

You need no compiler and no other program. The [zip](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51-functions-test-13492.zip) holds the same files and the source code. The source is there because the license asks for it; **you don't need it for the test.**

SHA-256 of the firmware to test:

```
898479292c0d75b370144635b1ac4981c220bffa1e67d74e86fd43f0dfdf2a63
```

## What is new since 1.3.4.90

- **Hover no longer starts by surprise.** The plane reacts to every change of the Hover signal, up or down. In 1.3.4.90, moving channel 6 back after a stick or the throttle had ended Hover started it again. Now moving it back only ends Hover.
- **Stunt ends once the stick passes 40 %**, where the plane starts the trick, and not at 70 %.
- **Two telemetry values.** TQly is a rough estimate of how many of the plane's answers arrive; 100 is a usual number, and it jumps around. RQly is how many % of them were strong. The plane sends no signal strength, and RSSI is always 100.

| Channel | Function |
| --- | --- |
| 1 to 5 | Aileron, elevator, throttle, rudder, flight mode |
| **6** | **Hover.** To high: on. To low: off. A stick movement or zero throttle ends it too. Use a switch that stays where you put it |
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

- **On a real plane, with 1.3.4.90:** light, trims, Stunt, sticks and modes. Reported in words.
- **In an emulator only, with this version:** Hover against a simulated plane that behaves as reported; with channel 6 at rest the same packets as 1.3.4.90; and the switches, trims and stunts of a recording of the plane's own transmitter.
- **Not included:** throttle trim up, and holding both sticks down and outwards, because it isn't known what they do.

The source of `P51_FUNCTIONS_13490_AETR.bin` is the same without patches 4 and 5 in the folder `source/` of the zip. Checksums are in [SHA256SUMS.txt](SHA256SUMS.txt).

## License

A changed version of the [DIY Multiprotocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module) firmware, copyright Pascal Langer and contributors. GNU General Public License, version 3 or later ([`LICENSE`](../../../LICENSE), [`NOTICE.md`](../../../NOTICE.md)). No warranty.
