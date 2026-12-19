# Installation walk-through (Windows 10/11)

| Step | Do | Expect |
|---|---|---|
| 1 | Install Python 3.10+ from python.org with "Add python.exe to PATH" | `py --version` prints 3.10 or newer |
| 2 | Verify the package: `Get-FileHash .\hopdiag-ng-collections-0.3.2-candidate.zip -Algorithm SHA256` | the value in `SHA256SUMS.txt` next to the zip |
| 3 | Unzip to a folder without special permissions, e.g. `C:\HOPDIAG-NG` | folder contains `Start-HOPDIAG-NG.cmd`, `app`, `host`, `sim`, `docs`, `firmware` |
| 4 | `cd C:\HOPDIAG-NG` then `py app\hdng_app.py --self-test` | ends with `SELF-TEST PASSED` (about 10 to 30 s) |
| 5 | Double-click `Start-HOPDIAG-NG.cmd` | browser opens the Collections page with a green RECEIVE-ONLY badge |
| 6 | Choose "Try it with a simulated transmitter", then "Start session" | prompts appear; the session ends on a results page |
| 7 | Nothing to install for the serial port: pyserial 3.5 is included (`host/third_party/mpmv2_cb6da60/lib/pyserial`) | - |

The application needs no other package: Python's standard library and the files in the zip. If `numpy` is installed
it is used to speed up one timing step; without it the result is the same.

Python 3.10 to 3.13 are supported. Tested here on 3.11, 3.12 and 3.13. (0.1.0 stalled on Python 3.12 and older once a
session finished: a programming error of mine, found on the operator's PC on 19 Dec 2026 and fixed in 0.2.0.)

If the page does not open, read the black window: it prints the address and the data folder. If port 8765 is in use,
start with `py app\hdng_app.py --http-port 8777`.

Uninstall: delete the folder. Your collections are in `Documents\HOPDIAG-NG Collections` and are not touched.

**Verified:** steps 4 to 6 on Linux with Python 3.11, 3.12 and 3.13, from a clean checkout and from the unpacked zip,
the page in headless Chrome. **On Windows:** 0.1.0 was started by the operator on Windows with Python 3.12 on
19 Dec 2026: the page opened and a simulated session ran and saved 32 captures and its analysis; the page then
stalled (the error above). 0.2.0 has not been run on Windows yet. Steps 4 to 6 are the check.
