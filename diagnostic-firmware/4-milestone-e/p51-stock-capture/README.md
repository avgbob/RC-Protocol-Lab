# P-51: record its own transmitter and the plane's answers, second run

> **Take the propeller off and leave it off.** In a stunt the motor speeds up by itself. Hold the plane down.
> **Don't fly with the listening firmware.** Flash your flight file again before you use the plane with your radio.

**This replaces the first package of 29 December 2026.** That run showed what Stunt, the light and the trims send. This one asks only what is still open, in 25 short steps.

## Download

| File | What it is for |
| --- | --- |
| **[P51-Capture-2026.12.30-866a5004.zip](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-stock-capture/P51-Capture-2026.12.30-866a5004.zip)** | **The program**, with both firmware files and the instructions. Unpack it and follow START-HERE.txt |
| [P51_M3N.bin](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-stock-capture/P51_M3N.bin) (75,296 bytes) | The listening firmware for this run. **Ready to flash, nothing to compile.** Also in the zip |
| [P51_OWN_ID_13480_AETR.bin](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-stock-capture/P51_OWN_ID_13480_AETR.bin) (117,616 bytes) | The way back: flash it afterwards. **Ready to flash, nothing to compile.** Also in the zip |
| [START-HERE.txt](START-HERE.txt) | The instructions. **Read them first** |

You need Windows, [Python 3.10 or newer](https://www.python.org/downloads/windows/) and a USB cable that carries data. The [source of the listening firmware](P51_M3N-source.zip) is there because the license asks for it; you don't need it for the run.

**About 15 to 20 minutes, plus flashing.** The battery run at the end takes up to 20 minutes more and can be left out. You can stop at any time and keep what was recorded. Nothing has to be carried around.

If you also do the [test of the firmware with Stunt, light and trims](../p51-functions-test), do that one first.

## What it asks

| Question | How |
| --- | --- |
| Does a short press of the left shoulder button switch between high and low rate? | Press and full sticks, in 6G, 3G and Manual |
| Is there a right shoulder button, and what does it do? | Short and long press in each mode. No such button: press Skip once |
| What does the plane do with Stunt and the stick directions that aren't recorded yet? | 12 short steps |
| What do both sticks down and outwards do? | In each mode, then full sticks |
| What does the throttle trim up do? | One step |
| What does the plane say when its battery gets weak? | The motor turns slowly until then |

The first program listened on one of the plane's four channels only, and so it lost the plane when it changed its channel. This one looks for the plane on all four.

An iRangeX IRX4 Plus module listens to the transmitter and the plane and sends nothing. At the end there is one results file, `P51-capture-(date).zip`, on your desktop. The program doesn't upload anything.

## What has been checked

- The first version ran on a real module, with a real P-51 and on Windows on 30 December 2026.
- What is new here (following the plane, the new steps) was tried **only with a simulated transmitter and plane**.
- The listening firmware is the same file as in the first run.

The source of `P51_OWN_ID_13480_AETR.bin` is in the [zip of its own test](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-iaf81f/diagnostic-firmware/4-milestone-e/p51-own-id-test/P51-own-ID-test.zip), in the folder `source/`. Checksums are in [SHA256SUMS.txt](SHA256SUMS.txt).

## License

GNU General Public License, version 3 or later ([`LICENSE`](../../../LICENSE), [`NOTICE.md`](../../../NOTICE.md)). No warranty. The firmware files are changed versions of the [DIY Multiprotocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module), copyright Pascal Langer and contributors. The program contains pyserial (BSD-3-Clause) and a part made from mpm-v2, copyright Raphael Coeffic (GPL-3.0).
