# P-51 second test

A shorter test that finds out which IDs a P-51 takes. It is for people who ran the first test from the program's own files. It uses the same program and the same firmware, so nothing has to be flashed again.

Two files change:

- **[steps.py](steps.py)**: the new list of steps
- **[engine.py](engine.py)**: can now also pair the long way

## How to run it

1. **Download both files.** Open each link above and use the download button at the top right of the file ("Download raw file").
2. **Swap them.** In the folder with the program's files, rename `steps.py` to `steps-old.py` and `engine.py` to `engine-old.py`. Then put the two new files there, named exactly `steps.py` and `engine.py`.
3. **Take the propeller off** and hold the plane down. Use a full battery.
4. **Start the test as before**, with the P51_E3 or P51_T3 firmware on the module, and follow the page. If it says "Welcome back", choose "Start from the beginning".
5. **Send the results file** that it saves on the desktop.

If everything connects, it takes 10 steps, about 7 minutes. If something fails, it adds steps by itself to find out why, up to 21 in all, about 20 minutes. The step numbers may then jump. A "no" is as useful as a "yes". You can stop at any time and still send the file.

Each step, also a repeated one, starts with the plane's battery unplugged and plugged in again, and with new pairing calls. The page tells you when.

**Never fly with this firmware.** Only switching off the radio ends the sending. STOP, closing the program or pulling the cable doesn't.

## What it asks

Short pairing means 14 confirmations. Long pairing means 28, with the timing of the original transmitter, while the module also listens for the plane's answer. The program sets all of this by itself.

Please don't repeat steps by hand from the radio. Receiver number 6 in the E3 firmware always sends 41000F with the long pairing. For every other ID only the program can send the long pairing, and only the program can send 09F013 on 21, 52, 36, 68.

| Step | ID | Pairing | Channels | Byte sum | If the answer is no |
| --- | --- | --- | --- | --- | --- |
| 1 | 090013 | short | 21, 52, 36, 68 | 28 | The plane isn't answering, so the test doesn't go on. |
| 2 | 41000F | long | 12, 42, 27, 57 | 80 | Once more, the same way. |
| 3 | 0900EF | short | 21, 52, 36, 68 | 248 | Long pairing. Still no: 0900F7 on 12, 42, 27, 57 (sum 0). |
| 4 | 09F013 | short | 18, 49, 33, 65 | 12 | Long pairing. Still no: the same ID once with the long pairing on 21, 52, 36, 68. A yes there means that the plane takes the middle byte but doesn't count it for the channels. |
| 5 | 000014 | short | 12, 42, 27, 57 | 20 | Long pairing. |
| 6 | 180004 | short | 21, 52, 36, 68 | 28 | Long pairing. |
| 7 | 280018 | short | 24, 55, 39, 71 | 64 | Long pairing. Still no, after a yes on step 6: 280000 on 12, 42, 27, 57 (sum 40). |
| 8 | A00018 | short | 24, 55, 39, 71 | 184 | Long pairing. |
| 9 | 090013 | short | 21, 52, 36, 68 | 28 | Don't trust the last no: the battery may be empty. |
| 10 | A0F0F0 | short | 21, 52, 36, 68 | 128 | Long pairing. Still no: 090013 once more. |

Step 10 comes only if steps 3 to 8 all connected, with either pairing, and step 9 did too. 0900F7, 280000 and A0F0F0 also get the long pairing after a no.

A no with the long pairing means that the plane refuses the ID only if step 2 connected. Otherwise the pairing itself could be the cause.

Checked in an emulator with made-up planes only. **It has not run on a real module or plane yet.**
