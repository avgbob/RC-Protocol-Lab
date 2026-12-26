# P-51 second test

A shorter test that finds out which IDs a P-51 takes. It is for people who ran the first test from the program's own files. It uses the same program and the same firmware, so nothing has to be flashed again.

Two files change:

- **[steps.py](steps.py)**: the new list of steps
- **[engine.py](engine.py)**: can now also pair the long way that one step needs

## How to run it

1. **Download both files.** Open each link above and use the download button at the top right of the file ("Download raw file").
2. **Swap them.** In the folder with the program's files, rename `steps.py` to `steps-old.py` and `engine.py` to `engine-old.py`. Then put the two new files there, named exactly `steps.py` and `engine.py`.
3. **Take the propeller off** and hold the plane down. Use a full battery.
4. **Start the test as before**, with the P51_E3 or P51_T3 firmware on the module, and follow the page. If it says "Welcome back", choose "Start from the beginning".
5. **Send the results file** that it saves on the desktop.

If everything connects, it takes 7 steps, about 5 minutes. If something fails, it adds steps by itself to find out why, up to 25 in all, about 20 minutes. The step numbers may then jump. A "no" is as useful as a "yes". You can stop at any time and still send the file.

**Never fly with this firmware.** Only switching off the radio ends the sending. STOP, closing the program or pulling the cable doesn't.

## What it asks

| Step | ID | Question |
| --- | --- | --- |
| 1 | 090013 | Does the known ID still work? |
| 2 | 41000F, long pairing | It failed with the short pairing. Was it the pairing? |
| 3 | 5133D4 | Does an ID with three new bytes work? |
| 4 | AECC2B | And its opposite, with every bit changed? |
| 5 to 7 | 00FF1D, FF1D00, 1D00FF | Does each byte work at 00 and at FF? |

After a "no" with a new ID, the test tries it again with the long pairing. If step 3 or 4 fails both ways, it goes on with smaller changes to find the limit.

Checked in an emulator with made-up planes only. **It has not run on a real module or plane yet.**
