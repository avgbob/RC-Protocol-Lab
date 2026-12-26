# P-51 connection test for Windows

A small Windows program that helps find out how the SAYZON P-51 toy plane connects to a radio. It talks to a 4-in-1 module over USB, goes through a list of tests, says when to plug the plane's battery in or out, and saves one results file on the desktop. Nothing is installed, and the program doesn't use the internet.

Choose one of the two downloads. The test and the firmware in them are the same.

| Download | Choose it if |
| --- | --- |
| **[P51-Test-Package-2026.12.26-fadf84b.zip](P51-Test-Package-2026.12.26-fadf84b.zip)** (11 MB) | You want the simplest way. Python is in it, so there is nothing to install. |
| **[P51-Test-Package-2026.12.26-fadf84b-needs-python.zip](P51-Test-Package-2026.12.26-fadf84b-needs-python.zip)** (0.7 MB) | You have Python 3.10 or newer from [python.org](https://www.python.org/downloads/windows/), or don't mind installing it. This one holds no Windows program files, only scripts you can read. |

Unpack it and open `START-HERE.html`. It explains every step.

## Safety

- **Take the propeller off** and hold the plane down. Never fly with this firmware.
- **The program can't switch the transmitter off.** STOP, closing the program or pulling the cable doesn't end it. Only switching off the radio does.
- Save your module's own firmware first, so that you can go back to it. `START-HERE.html` says how.

## What you need

- A P-51 with a full battery, and a radio with EdgeTX
- An iRangeX IRX4 Plus module. The firmware was made for it.
- The firmware **P51_E3** (in the package) or [**P51_T3**](../p51-channels-or-id-test) on the module. With any other firmware the test doesn't run.
- Windows 10 or 11, 64-bit, and a USB cable that carries data

## What has been checked

| What | Result |
| --- | --- |
| The test list, on the compiled e3 firmware in an emulator with made-up planes | Passes |
| Start on Windows | On two clean Windows machines both packages started and ended normally, without a module, and Windows Defender found nothing in them. Another PC can judge differently. An earlier build also started on one real PC. |
| With a real module and a real P-51 | **Not confirmed yet** |

"Connected" means at least 5 good answers from the plane in 3 seconds. That limit is a guess.

If your antivirus blocks something, leave it blocked and report it here. `SHA256SUMS.txt` has the checksums.

## Source and license

- `program/`: the program's own files, the same as in the package. `app.py` is the start.
- `package/`: the start file, the instructions, and the firmware's complete source with how it was built.
- `package-without-python/`: the start file, the instructions and the notice of the small package.
- `build.py`: makes the package again from these files, official Python and pyserial. With `--without-python` it makes the small one.

GNU General Public License, version 3 or later (`program/LICENSE`), without any warranty. The firmware is a changed version of the [DIY Multiprotocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module) by Pascal Langer and contributors. The large package also holds Python (PSF License), and both hold pyserial (BSD-3-Clause).
