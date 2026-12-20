# H1 operator procedure: put the receive-only firmware on the IRX4, check it answers, put your firmware back

About 30 minutes. **Nothing transmits** during this procedure: no aircraft, no transmitter, the module out of the radio.
You do every step yourself, one at a time; stop at the first STOP and send me what the step shows. Background and the
reasons behind each step: `CHECKPOINT_H1_STOPGATE.md`.

What this proves when it passes:
- the IRX4 takes the firmware over USB;
- it starts and answers as receive-only;
- all four radio chips respond;
- USB communication works;
- you can put your own firmware back over USB alone.

It does **not** test radio reception (that is the next checkpoint).

## What you need

| Item | Where |
|---|---|
| HOPDIAG-NG checkout at `research/hopdiag-ng-irx4-beta` (any commit from `23af1fe` on: the firmware is unchanged) | your PC, e.g. `C:\RC-Protocol-Lab` |
| Arduino CLI 1.5.1 with the board core `multi4in1:STM32F1` 1.3.1 | already installed (Codex built with it on your PC) |
| `dfu-util.exe` and `maple-reset.exe` from that board core | found in step 1 |
| Flash Multi (your usual MULTI flashing tool) | for putting your firmware back |
| The firmware you want on the module afterwards (the restore file) | one of the three in the table in step 3 |
| A folder for this session | `C:\hdng-h1` (new, empty) |

Use a Command Prompt (`cmd`) in the checkout folder: `cd /d C:\RC-Protocol-Lab\hopdiag-ng`.

## Steps

**Step 1. Find the flashing tools** (reads the disk only)
```
dir /s /b "%LOCALAPPDATA%\Arduino15\packages\multi4in1\dfu-util.exe" "%LOCALAPPDATA%\Arduino15\packages\multi4in1\maple-reset.exe"
```
- Expected: one full path for each, ending in `\dfu-util.exe` and `\maple-reset.exe`. Write both paths down; below they
  are `<DFU>` and `<RESET>`.
- STOP if either is missing.

**Step 2. Build the image** (offline compile, no hardware)
```
py tools\build_irx4_candidate.py --out C:\hdng-h1\build
```
- `C:\hdng-h1\build` must not exist yet (the builder refuses an existing folder).
- Expected: it prints a JSON report, and the file `C:\hdng-h1\build\hdng-rx-irx4plus-UNSIGNED-INSPECTION-ONLY.bin` exists.
- STOP if it prints an error (the details are in `C:\hdng-h1\build\compile.log`).

**Step 3. Choose and check the files** (reads files only). Copy the firmware you want back afterwards into `C:\hdng-h1`:

| Restore file | Bytes | Comes from |
|---|---|---|
| `mm-stm-xn297dump-usbdebug-v1.3.4.77.bin` | 59,116 | GitHub Actions run 50358761601, artifact 17253499512 |
| `HOPDIAG341_USB.bin` | 93,216 | `research\F35_SGF22_FINAL_20261217\firmware\bin\` |
| `F35_V11_AETR.bin` | 117,700 | `research\F35_TIMING_CALIBRATION_20261217\firmware\production_reference\` |

```
py tools\h1_check_files.py --image C:\hdng-h1\build\hdng-rx-irx4plus-UNSIGNED-INSPECTION-ONLY.bin --restore C:\hdng-h1\<restore file>
```
- Expected: `image OK … 25960 bytes 05b46c39…`, `restore OK …`, then `OK: both files are the expected ones`.
- STOP on `MISMATCH`, `UNKNOWN` or `MISSING`. Do not flash.

**Step 4. Prepare the module.**
- Take the IRX4 out of the radio. Nothing else is connected to it.
- Plug its own USB socket into the PC.
- Start `Start-HOPDIAG-NG.cmd`. Close every other program that could use the module's COM port (Flash Multi, PuTTY, a
  browser recorder page).

**Step 5. See the module** (opens no port)
- In HOPDIAG-NG, open **Hardware check** (top menu) and choose **Check attached devices**.
- Expected: one row with USB ID `1EAF:0004`, "driver working". Write down its COM port; below it is `<PORT>`.
- STOP if there is no `1EAF:0004` row, or the driver has a problem.

**Step 6. Identify what it runs now** (listens; sends nothing)
- Under "Identify the firmware on one port", choose `<PORT>`, then **Step 1: listen**, and type the approval sentence.
- Expected: after up to 35 s, either a firmware name, or UNIDENTIFIED. Both are fine; write it down. A module out of the
  radio often prints nothing.
- STOP only on an error opening the port (something else is using it).
- Then close HOPDIAG-NG so the port is free.

**Step 7. Flash the receive-only image** (your go needed: this changes the module)
```
"<RESET>" <PORT> 2000
"<DFU>" -a 2 -d 1eaf:0003 -D C:\hdng-h1\build\hdng-rx-irx4plus-UNSIGNED-INSPECTION-ONLY.bin -R
```
- Expected: the COM port disappears for a moment, and dfu-util shows a download progressing to 25960 bytes and ends with
  a "Download done" line (wording varies slightly between dfu-util versions).
- If dfu-util says `No DFU capable USB device available`: unplug the module, run the dfu-util line again, and plug the
  module in while it waits (this catches the bootloader window).
- STOP on any other error, and go to Recovery.

**Step 8. Check it starts.** Look at the module LED.
- Expected: **two short flashes every two seconds**.
- STOP if the LED is off, steady, or a different pattern: go to Recovery.

**Step 9. Ask it who it is** (sends one word, `info`)
- Start HOPDIAG-NG. Run **Check attached devices** again (expected: `1EAF:0004` again; the COM number may change).
- **Step 1: listen** on the new port. Expected: UNIDENTIFIED or "hdng-rx (boot line only)".
- Then **Step 2: send info**.
- Expected: **RECEIVE-ONLY**, firmware `hdng-rx 0.2.1-candidate`. The saved file (`hardware-checks\identify-…-probe-….json`)
  contains this line:
  ```
  @ok hdng-rx=1 fw=0.2.1-candidate dev=irx4 tx=never chip=nrf24 … guard=0 raw=0 drop=0 ovf=0 usbdrop=0 chips=nrf24:1,cc2500:1,a7105:1,cyrf6936:1
  ```
- `chips=` shows which radio chips answered; all four should be `:1`. **Write down any `:0`.** It is a finding, not a
  failure.
- STOP if the state is not RECEIVE-ONLY, or `tx=never` / `guard=0` is missing.

**Step 10. USB check**
- On the session page, choose IRX4 module, then **Look for ports** and **Test this port**, and type the approval
  sentence.
- Expected: "Receive-only firmware found (module firmware 0.2.1-candidate)" and the radio chips listed.
- Then unplug the module, wait 5 s, plug it back in, and repeat **Test this port**: the same answer.
- STOP if the second test fails after replugging.
- Close HOPDIAG-NG.

**Step 11. Put your firmware back** (your go needed)
- Use Flash Multi as you normally do over USB, with the restore file from step 3.
- Expected: Flash Multi completes. Then **Check attached devices** shows `1EAF:0004`, and **Step 1: listen** gives the
  same result as in step 6.
- If Flash Multi cannot reach the module, use the dfu-util line from step 7 with the restore file instead of the
  hdng-rx image (same command, other file).

**Pass:** steps 5 to 11 all as expected. H1 is then done, and the next checkpoint (radio reception) can be prepared.

## Recovery (if step 7, 8 or 11 goes wrong)

Try these in order. Stop after the first that works.
1. **USB again:** run the step 7 dfu-util line with the **restore file**.
2. **Catch the bootloader:** unplug the module, start the dfu-util line, plug the module in while it waits.
3. **Flash Multi**, unplug/replug as it asks.
4. **Hard recovery** (needs a 3.3 V USB-serial adapter and the BOOT0 jumper): stop here and tell me. We go through it
   together. Never write the hdng-rx image at address `0x08000000`: that would overwrite the bootloader.

The module keeps its 8 KB USB bootloader through all of this. Both dfu-util and Flash Multi write only above it, so a
failed flash is recoverable by steps 1 to 3.

## What to send me

- The output of steps 1, 2 (last lines), 3 and 7.
- The LED pattern you saw in step 8.
- The `identify-…json` files from steps 6 and 9: HOPDIAG-NG's data folder, subfolder `hardware-checks`.
- What step 10 showed before and after replugging.
- The result of step 11.
