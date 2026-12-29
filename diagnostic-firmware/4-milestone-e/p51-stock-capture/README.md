# P-51: record its own transmitter and the plane's answers

> **Take the propeller off and leave it off.** In a stunt the motor speeds up by itself.
> **Don't fly with the listening firmware.** Flash your flight file again before you use the plane with your radio.

**[Download the package](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-d8wfpt/diagnostic-firmware/4-milestone-e/p51-stock-capture/P51-Capture-2026.12.29-763f4ce9.zip)**, unpack it and follow [START-HERE.txt](START-HERE.txt), which is also in the zip.

A page in your browser leads you through 50 steps with the plane's own transmitter: Stunt, Hover, light, trims, flight modes and sticks. An iRangeX IRX4 Plus module listens to the transmitter and the plane. It sends nothing. This takes about 35 minutes, plus flashing and an optional battery run-down of up to 20 minutes. You can stop at any time and keep what was recorded.

You need Windows, [Python 3.10 or newer](https://www.python.org/downloads/windows/) and a USB cable that carries data. At the end there is one results file, `P51-capture-(date).zip`, on your desktop. The program doesn't upload anything.

| File | What it is |
| --- | --- |
| `P51-Capture-2026.12.29-763f4ce9.zip` | The package: the program as readable Python files, both firmware files, `START-HERE.txt` |
| `P51_M3N.bin` | Only the listening firmware, the same file as in the package |
| `P51_M3N-source.zip` | Complete source of the listening firmware and how it was built |

The package also holds `P51_OWN_ID_13480_AETR.bin`, the earlier bench-test file, to flash again afterwards. Its complete source is in the [zip of its own test](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-iaf81f/diagnostic-firmware/4-milestone-e/p51-own-id-test/P51-own-ID-test.zip), in the folder `source/`.

## What has been checked

- The program ran with a simulated transmitter and plane, and its decoding was compared with real P-51 recordings of 20 December 2026. It has **not** run with a real module, with a real P-51 or on Windows yet.
- The listening firmware has been in use on another IRX4 Plus since 25 December 2026.

Checksums are in [SHA256SUMS.txt](SHA256SUMS.txt).

## License

GNU General Public License, version 3 or later ([`LICENSE`](../../../LICENSE), [`NOTICE.md`](../../../NOTICE.md)). No warranty. The firmware files are changed versions of the [DIY Multiprotocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module), copyright Pascal Langer and contributors. The program contains pyserial (BSD-3-Clause) and a part made from mpm-v2, copyright Raphael Coeffic (GPL-3.0).
