# P-51 with Stunt, light and trims: untested bench file

> **Take the propeller off, and don't fly with it.** This firmware has only run in an emulator, never on a real module.
> **The motor can start by itself:** a stunt speeds it up, and if the radio is switched off and on while the plane is connected and the throttle is up, the motor runs again at once. Pull the throttle all the way down before you switch the radio on.
> **Channels 10, 11 and 12 must be in the middle or empty.** At either end the plane gets a full trim.

## Ready to flash, nothing to compile

| File | What it is for |
| --- | --- |
| **[P51_FUNCTIONS_13490_AETR.bin](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51_FUNCTIONS_13490_AETR.bin)** (117,920 bytes) | **The firmware to test.** Copy it to the radio's SD card and flash it as it is |
| [P51_OWN_ID_13480_AETR.bin](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51_OWN_ID_13480_AETR.bin) (117,616 bytes) | The way back: the earlier file |
| [TEST-SHEET.txt](TEST-SHEET.txt) | How to flash it, and what to try. About 20 minutes, plus flashing. **Read it first** |

You need no compiler and no other program. The [zip](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51-functions-test.zip) holds the same files and the source code. The source is there because the license asks for it; **you don't need it for the test.**

SHA-256 of the firmware to test:

```
fbc3edb863f16cc67793e1ff57afe679bfa1c70ac0d297e812ae7a1a5593c638
```

It is `P51_OWN_ID_13480_AETR.bin` with three functions of the plane's own transmitter added. IDs, pairing and throttle are unchanged.

| Channel | Function |
| --- | --- |
| 1 to 6 | As before: aileron, elevator, throttle, rudder, flight mode, Hover |
| **7** | **Stunt.** Switching to high starts it, once more stops it. It ends by itself after 4 seconds, or about 0.4 seconds after aileron or elevator goes far out. It doesn't start with the throttle at its lowest |
| **8** | **Light.** High is off |
| 9 | Nothing |
| **10, 11, 12** | **Trims:** aileron, elevator, rudder. The middle is neutral |

## Stunt and a stick direction

Stunt and a stick work together. Start Stunt on channel 7, then push aileron or elevator all the way within 4 seconds. The plane does the trick, and Stunt switches itself off about 0.4 seconds after the stick reaches its end. A half stick or the rudder doesn't end it.

The plane's own transmitter sends no separate code for a roll or a loop. In all 32 recorded stunts it sent the Stunt bit and the normal stick position, nothing else.

What the plane did with **its own transmitter**, on the bench, as its owner reported it:

| Stick during Stunt | 6G | 3G | Manual |
| --- | --- | --- | --- |
| Aileron right | roll | "something else" | nothing |
| Aileron left | roll | not recorded | not recorded |
| Elevator back | loop | nothing | nothing |
| Elevator forward | nothing | not recorded | not recorded |
| Aileron and elevator together, or half stick | not recorded | not recorded | not recorded |

**This firmware, in an emulator only:** it sends every one of these combinations in the same way, as the Stunt bit and the stick. With the stick movements of the 32 recorded stunts, 31 end within 0.1 seconds of the original. The other one ended early in the recording without a stick being moved, probably by a second press of the button. What the plane does with this firmware isn't known yet; that is what the test sheet asks.

## Files

| In the zip | What it is |
| --- | --- |
| `P51_FUNCTIONS_13490_AETR.bin` | The firmware to test, version 1.3.4.90, for the iRangeX IRX4 Plus, channel order AETR |
| `TEST-SHEET.txt` | What to do and what to write down |
| `way-back/P51_OWN_ID_13480_AETR.bin` | The earlier file, to go back to |
| `source/` | Only for people who want to read or change the code. Not needed for the test |

Checked in an emulator only: with the new channels at rest it sends the same packets as the earlier file, and it makes the same Stunt, light, Hover, flight mode and trim settings as a recording of the plane's own transmitter. Not included: throttle trim up, and holding both sticks down and outwards, because it isn't known what that does. Checksums are in [SHA256SUMS.txt](SHA256SUMS.txt).

## License

A changed version of the [DIY Multiprotocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module) firmware, copyright Pascal Langer and contributors. GNU General Public License, version 3 or later ([`LICENSE`](../../../LICENSE), [`NOTICE.md`](../../../NOTICE.md)). No warranty.
