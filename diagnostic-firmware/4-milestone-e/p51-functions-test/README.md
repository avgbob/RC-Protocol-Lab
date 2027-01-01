# P-51 with Stunt, light, trims and Hover

> **Take the propeller off, and don't fly with it.** This version, 1.3.4.93, passed its bench test on one real plane, with one Hover quirk described below. It has never flown.
> **The motor can start by itself:** a stunt speeds it up, and if the radio is switched off and on while the plane is connected and the throttle is up, the motor runs again at once. Pull the throttle all the way down before you switch the radio on.
> **Channels 10, 11 and 12 must be in the middle or empty.** At either end the plane gets a full trim.

**No further test is needed.** 1.3.4.94 was withdrawn on 1 January 2027; please go back to 1.3.4.93 if you have flashed it.

## Ready to flash, nothing to compile

| File | What it is for |
| --- | --- |
| **[P51_FUNCTIONS_13493_AETR.bin](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51_FUNCTIONS_13493_AETR.bin)** (118,592 bytes) | **The current firmware.** Copy it to the radio's SD card and flash it as it is |
| [P51_FUNCTIONS_13492_AETR.bin](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51_FUNCTIONS_13492_AETR.bin) (118,544 bytes) | The way back: the version before, **with the Hover fault below** |
| [TEST-SHEET.txt](TEST-SHEET.txt) | How to flash it, and the bench test, which was done on 1 January 2027. **Read the flashing and safety part first** |

You need no compiler and no other program. The [zip](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-functions-test/P51-functions-test-13493.zip) holds the same files and the source code. The source is there because the license asks for it; **you don't need it for the test.**

SHA-256 of the current firmware:

```
1035941ea2423541b0485d5eb3e3267699293a1bee79e33057729af7be76f3e7
```

## What is new

- **Hover (1.3.4.93):** the plane ends Hover when aileron, elevator or rudder passes about 39 %. In 1.3.4.92 the module assumed that at 8 %, so after a small stick movement channel 6 worked the wrong way round. Now both use the same limit. **One quirk:** between about 36 % and 42 % the module can't be sure. If a stick is let go in that range before the plane has ended Hover, moving channel 6 back does nothing and each change to high switches Hover over. A stick past half or zero throttle puts everything right.
- **TQly (1.3.4.93):** a new scale. In 1.3.4.92 it stood at 255, the top of the scale. Now 100 means about 29 answers a second. In the bench test it showed 172 to 193. The plane answers less often on some channels, so around 20 can still be a good link. RQly is how many % of the answers were strong. The plane sends no signal strength, and RSSI is always 100.
- **Since 1.3.4.92:** Hover no longer starts again when channel 6 goes back, and Stunt ends once the stick passes 40 %.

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

- **On one real plane, with this version, propeller off, reported in words:** Hover, Stunt during Hover, 30 seconds with the radio off (connected again in about 2 seconds, motor off), range (312 paces at full power, 120 steps in range mode), surface directions as with the plane's own transmitter, full throttle, 45 minutes on one battery. Sticks, modes, light, trims and Stunt in 6G were checked with 1.3.4.92.
- **Never seen:** the plane's low battery warning. **Never flown.**
- **Not included:** throttle trim up, and holding both sticks down and outwards, because it isn't known what they do.

The source of `P51_FUNCTIONS_13492_AETR.bin` is the same without patch 6 in the folder `source/` of the zip. Checksums are in [SHA256SUMS.txt](SHA256SUMS.txt).

## License

A changed version of the [DIY Multiprotocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module) firmware, copyright Pascal Langer and contributors. GNU General Public License, version 3 or later ([`LICENSE`](../../../LICENSE), [`NOTICE.md`](../../../NOTICE.md)). No warranty.
