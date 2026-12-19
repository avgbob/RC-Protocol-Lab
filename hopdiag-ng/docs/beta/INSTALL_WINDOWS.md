# Installation walk-through (Windows 10/11)

| Step | Do | Expect |
|---|---|---|
| 1 | Install Python 3.10+ from python.org with "Add python.exe to PATH" | `py --version` prints 3.10 or newer |
| 2 | Verify the package: `Get-FileHash .\hopdiag-ng-collections-0.1.0-beta.zip -Algorithm SHA256` | the value in `SHA256SUMS.txt` next to the zip |
| 3 | Unzip to a folder without special permissions, e.g. `C:\HOPDIAG-NG` | folder contains `Start-HOPDIAG-NG.cmd`, `app`, `host`, `sim`, `docs`, `firmware` |
| 4 | `cd C:\HOPDIAG-NG` then `py app\hdng_app.py --self-test` | ends with `SELF-TEST PASSED` (about 10 to 30 s) |
| 5 | Double-click `Start-HOPDIAG-NG.cmd` | browser opens the Collections page with a green RECEIVE-ONLY badge |
| 6 | Choose "Try it with a simulated transmitter", then "Start session" | prompts appear; the session ends on a results page |
| 7 | Only for the module: `py -m pip install pyserial` | "Successfully installed pyserial" |

The application needs no other package. It uses the Python standard library and the files in the zip.

If the page does not open, read the black window: it prints the address and the data folder. If port 8765 is in use,
start with `py app\hdng_app.py --http-port 8777`.

Uninstall: delete the folder. Your collections are in `Documents\HOPDIAG-NG Collections` and are not touched.

**Verified here:** steps 4 to 6 on Linux with Python 3.13 from a clean checkout and from the unpacked zip, the page in
headless Chrome. **Not verified here:** the same steps on a Windows computer (no Windows machine in the build
environment). The launcher and the paths use only standard Python and were written for Windows; step 4 is the check.
