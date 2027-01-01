# P-51 with Stunt, light, trims and Hover

> **Not flown yet, so keep the propeller off.** 1.3.4.95 passed its Hover check on one real plane on the bench. Everything else was tested there with 1.3.4.93, and only Hover is different.
> **The motor can start by itself:** a stunt speeds it up, and if the radio is switched off and on while the plane is connected and the throttle is up, the motor runs again at once. Pull the throttle all the way down before you switch the radio on.
> **Channels 10, 11 and 12 must be in the middle or empty.** At either end the plane gets a full trim.

**Current version: 1.3.4.95.** All known functions of the plane's own transmitter work, except two listed under "Not included". The bench tests are done, and no further test is needed.

## Ready to flash, nothing to compile

| File | What it is for |
| --- | --- |
| **[P51_FUNCTIONS_13495_AETR.bin](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51_FUNCTIONS_13495_AETR.bin)** (118,320 bytes) | **The current firmware.** Copy it to the radio's SD card and flash it as it is |
| [P51_FUNCTIONS_13493_AETR.bin](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51_FUNCTIONS_13493_AETR.bin) (118,592 bytes) | The way back: the version that was tested in full on 1 January 2027, **with the Hover quirk below** |
| [TEST-SHEET.txt](TEST-SHEET.txt) | How to flash it, and the Hover check with its results. **Read the flashing and safety part first** |

You need no compiler and no other program. The [zip](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51-functions-test-13495.zip) holds the same files and the source code. The source is there because the license asks for it; **you don't need it for the test.**

SHA-256 of the current firmware:

```
ffb9833a119c96538d09afca051869bda5a2cf70c67c99cdfdf3c3394710ab13
```

## What is new

- **Hover (1.3.4.95):** channel 6 works like the Hover button on the plane's own transmitter. Each change to high is one press, which starts Hover or ends it. Going back to low does nothing. In 1.3.4.93 channel 6 was an on/off switch and could get out of step with the plane when a stick was let go at about 36 to 42 %. That can't happen any more.
- **TQly (1.3.4.93):** a new scale. In 1.3.4.92 it stood at 255, the top of the scale. Now 100 means about 29 answers a second. In the bench test it showed 172 to 193. The plane answers less often on some channels, so around 20 can still be a good link. RQly is how many % of the answers were strong. The plane sends no signal strength, and RSSI is always 100.
- **Since 1.3.4.92:** Hover no longer starts again when channel 6 goes back, and Stunt ends once the stick passes 40 %.

| Channel | Function |
| --- | --- |
| 1 to 4 | Aileron, elevator, throttle, rudder |
| 5 | Flight mode: low is Manual, middle is 3G (damping), high is 6G |
| **6** | **Hover, one press for each change to high:** on, or off. Back to low does nothing, so the switch position doesn't show whether Hover is on. Aileron, elevator or rudder past about 40 %, or zero throttle, ends it too; one press starts it again. A switch that springs back suits it best |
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

- **On one real plane, with this version, propeller off, reported in words:** Hover starts and ends with one press each, going back to low does nothing, and one press is enough after a stick let go at 37 %, at 40 % or past half. With the throttle closed a press does nothing. In an emulator, everything else it sends is the same as in 1.3.4.93.
- **On one real plane, with 1.3.4.93, propeller off, reported in words:** Hover, Stunt during Hover, 30 seconds with the radio off (connected again in about 2 seconds, motor off), range (312 paces at full power, 120 steps in range mode), surface directions as with the plane's own transmitter. Then full throttle twice and 45 minutes on one battery without a dropout. Sticks, modes, light, trims and Stunt in 6G were checked with 1.3.4.92.
- **Connecting** took from under 1 second to 5 seconds in these tests.
- **Never seen:** the plane's low battery warning. **Never flown.**
- **Not included:** throttle trim up, and holding both sticks down and outwards, because it isn't known what they do.

The source of `P51_FUNCTIONS_13493_AETR.bin` is the same without patch 7 in the folder `source/` of the zip. Checksums are in [SHA256SUMS.txt](SHA256SUMS.txt).

## License

A changed version of the [DIY Multiprotocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module) firmware, copyright Pascal Langer and contributors. GNU General Public License, version 3 or later ([`LICENSE`](../../../LICENSE), [`NOTICE.md`](../../../NOTICE.md)). No warranty.
