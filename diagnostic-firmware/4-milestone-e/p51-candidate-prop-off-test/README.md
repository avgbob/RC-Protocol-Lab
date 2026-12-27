# P-51 candidate firmware: propeller-off test only

> **This is a test build, not a flight release. Take the propeller off, and don't fly with it.**
> **The motor can start by itself:** if the radio is switched off and on while the plane is connected and the throttle is up, the motor runs again at once. This happened on a real plane.

This is **candidate** firmware: it is meant to become the firmware for flying the SAYZON P-51, and this is its test on a bench. It isn't part of the [diagnostic test program](../p51-test-program), and that program doesn't work with it.

**[Open the test sheet](TEST-SHEET.md)** for flashing, six steps of about ten minutes in all, and the way back.

| File | What it is |
| --- | --- |
| [P51_CANDIDATE_PROP_OFF_TEST.bin](P51_CANDIDATE_PROP_OFF_TEST.bin) | The candidate firmware, 33,720 bytes |
| [TEST-SHEET.md](TEST-SHEET.md) | What to do, what to watch, what to write down |
| [P51_CANDIDATE-source.zip](P51_CANDIDATE-source.zip) | Its complete source and how it was built |
| [SHA256SUMS.txt](SHA256SUMS.txt) | Checksums |

For the iRangeX IRX4 Plus, channel order AETR. The way back is the diagnostic firmware [P51_E3_AETR.bin](../e3-channel-orders/P51_E3_AETR.bin), or a backup of your module's own firmware.

## First result on a real plane

On 27 December 2026 it ran on one iRangeX IRX4 Plus module with one P-51, propeller off. This was reported in words, without a log. One plane doesn't show how others behave.

| Question | Result |
| --- | --- |
| Does it connect by itself? | Yes, within about a second, with receiver numbers 19 and 63 |
| Do the controls work? | Yes, after the throttle was moved up a little and back down |
| Only the radio restarts, throttle down | The controls came back within about a second, and the motor stayed off |
| Does the motor stop when the signal stops? | Yes, at once |
| Paired with the throttle at half | The motor stayed off until the stick had been all the way down |
| **Radio off and on with the throttle at half** | **The motor started again by itself** |
| Plane battery changed, radio left on | It doesn't connect by itself. Press Bind, or switch the radio off and on |

Not tested: range, a whole battery, the direction of the controls, the flight modes, and flying.

## What is new in it

- The P-51 has a type of its own: protocol SGF22 (97), type P51 (6).
- It connects by itself at every start, without the Bind button.
- After it has paired, the motor stays off until the throttle stick has been all the way down once.

## Known limits of the motor hold

1. **The motor can start by surprise after a restart.** If the radio or the module restarts while the plane is still connected, the hold is gone and the motor follows the stick at once. This was seen on a real plane. Always pull the throttle all the way down before you switch the radio on.
2. **A plane in the air could lose its motor.** If the module restarts and the plane has let go of the connection, the motor stays off until the stick has been all the way down. This is one reason why this build isn't for flying.
3. **Wrong radio settings defeat it.** With another channel order or a reversed throttle, moving a stick can start the motor. The test sheet says how to check this first.

## One plane at a time

Everybody who uses this file sends the same IDs. Two of these radios near each other could control the same plane. The firmware also connects to any plane of this kind that is waiting nearby, so switch on only your own.

## License

A changed version of the [DIY Multiprotocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module) firmware, copyright Pascal Langer and contributors. GNU General Public License, version 3 or later ([`LICENSE`](../../../LICENSE), [`NOTICE.md`](../../../NOTICE.md)). No warranty.
