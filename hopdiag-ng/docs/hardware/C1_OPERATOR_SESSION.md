# C1 operator session: install from the radio, guided F35 collection over USB, restore from the radio

About 60–75 minutes:
- Your **module never transmits** (receive-only firmware).
- The **F35 transmitter** is used normally, as its owner does.
- **Your radio's internal RF stays off.**

Do one step at a time, and stop at the first STOP. When you stop, send me what you see, plus the files listed under
"What to send me".

Equipment:
- FrSky Taranis Q X7 with EdgeTX 2.11.4;
- iRangeX IRX4 Plus in the external module bay;
- USB cable from the module's own USB socket to the PC;
- SAYZON F35 transmitter and aircraft, **propellers removed or motor unplugged**;
- the PC with the HOPDIAG-NG checkout on `research/hopdiag-ng-irx4-beta`, pulled after the hand-off message.

Words the app uses:
- "**transmitter**" is the F35 transmitter;
- "**receiver**" is the F35 aircraft (its receiver).

The Q X7 is only the module's power supply and flashing tool in this session: it stays on throughout, with internal
RF off.

## Part A: before anything is flashed (10 min)

**A0. Update the checkout** (any time now). In `C:\RC-Protocol-Lab`:
```
git pull
git log -1 --format=%h
```
Expected: `dd3606e` or later on `research/hopdiag-ng-irx4-beta`. Then `cd hopdiag-ng`.


**A1. Get the candidate and check it** (reads files only)

**Candidate: hdng-rx 0.3.1.** Codex's reproducible Windows build (`eb88faa`) of source `dd3606e`. Two clean builds
were identical. A Linux build of the same source gives the same 27,376-byte application body.
- 0.3.0 (`18c6c974`, `1a718d16…`) is **withdrawn**: it hangs on the first module-bay byte (C1-01).

Download:
https://github.com/avgbob/RC-Protocol-Lab/raw/eb88faaaf9535fa93d0ce814bd4409787ab5757a/hopdiag-ng/results/irx4_c1_dd3606e/hdng-rx-irx4plus-0.3.1-candidate-EDGETX-UNTESTED.bin

```
certutil -hashfile hdng-rx-irx4plus-0.3.1-candidate-EDGETX-UNTESTED.bin SHA256
py tools\edgetx_multi_check.py hdng-rx-irx4plus-0.3.1-candidate-EDGETX-UNTESTED.bin
```

Expected:
- SHA-256 `d852e201b1afcae492f6a38d81d88d95423b6fec57dd28274f92416e846c0790`;
- 27,400 bytes;
- `multi-x00001bfd-00030100 … version 0.3.1.0 … ACCEPTED by EdgeTX for an external module`.

STOP on any difference.

**A2. Check your restore file** (the normal MultiProtocol .bin that you will put back). You can do this now, before
the candidate is published.
```
py tools\edgetx_multi_check.py <your normal multi .bin>
```
Expected: `ACCEPTED by EdgeTX for an external module`. STOP if it says REFUSED. Keep this file's name and SHA-256.

**A3. Put both files on the radio's SD card**, in `/FIRMWARE`. Use short names, e.g. `HDNG031.bin` and
`MULTIRES.bin`. Then eject the card cleanly.

**A4. Make a dedicated model on the radio** (e.g. "HDNG"):
- **Internal RF: OFF.** The Q X7's own module would otherwise transmit on 2.4 GHz and pollute every capture.
- External RF: MULTI, any protocol.

Do not bind anything with this model.

**A5. Before flashing, with the normal MultiProtocol still on the module:** select the HDNG model and note what the
radio shows for the external module (protocol, status). This is the reference for the restore check in Part D.

## Part B: install from the radio and check identity (10 min)

**B1. Flash.** USB unplugged; the module in the bay; radio on.
1. SYS → SD card → FIRMWARE → `HDNG031.bin`.
2. Choose **Flash ext. Multi**.
3. Wait for the success message.

STOP if:
- EdgeTX refuses the file;
- writing fails;
- the radio reports an error.

In any of these cases, go to Recovery R1.

**B2. Radio view.** With the HDNG model selected, the radio should show the module answering with an invalid / no
protocol, and version 0.3.1.0 in the module status. Note exactly what it shows, and take a photo if you can.
- This is expected: the firmware has no transmit protocol.
- If the radio shows nothing at all, note it and continue. Telemetry is not needed for the collection.
- The radio may sound telemetry or "no protocol" alerts. They are expected and harmless; silence them if you wish.

**B3. Plug USB, then run the hardware check.** Run `Check-Hardware.cmd` (no port is opened).

Expected: a `1EAF:0004` serial port.
- If only `1EAF:0003` (the bootloader) appears: unplug USB, wait 3 s, plug it in again.
- STOP if no port appears after two tries.

**B4. Light.** Two short flashes every 2 seconds. STOP if the pattern is different.

**B5. Identify in the app.** Start `Start-HOPDIAG-NG.cmd`, IRX4 module, choose the port, "Test this port".

Expected:
- `Receive-only firmware found (module firmware 0.3.1-candidate)`;
- all four radio chips answer "yes".

STOP if the firmware is not found, or if a chip answers NO.

## Part C: guided F35 collection (30–40 min)

**C1. Prepare:**
- the F35 transmitter **off**;
- the aircraft unpowered, propellers removed;
- the transmitter about 1 m from the module's antenna;
- the radio stays on, HDNG model, internal RF OFF.

**C2. Declare the controls.** In the app, "Setup":
- `throttle`: one-way;
- `rudder`: self-centring;
- `elevator`: self-centring;
- `aileron`: self-centring.

**C3. Start the session.**
- In the start form, leave the advanced settings as they are.
- Tick the three checks. The radio check now reads: "the radio's own internal RF module is OFF".

**C4. Follow the app's prompts one at a time.** They are, in order:
1. "everything off" (baseline): the F35 transmitter and aircraft off. The Q X7 stays on: it powers the module, and
   its internal RF is off;
2. transmitter on alone (throttle at minimum, as you normally switch it on);
3. "power the RECEIVER on now": power the aircraft so it binds, as you normally do. A capture is already running;
4. both on, controls at rest;
5. each control to the position the app names, held until the app moves on;
6. the automatic follow-up may ask for one more state or one re-bind ("switch the RECEIVER off, wait 3 seconds, on
   again"): it asks only for physical actions.

Do each step when it is asked, and not before. The bind capture is armed before the prompt appears, so act only when
you see it.

**C5. What the app should establish for the F35** (the session summary and the live terminal show it):
- XN297 framing found through the chip preamble;
- frames of the transmitter alone and of the bind;
- link channel;
- bind transition (same or new address);
- check coverage;
- hop channels;
- each control attributed to payload bytes;
- timing.

These are regression references for us, not values the program was given.

**C6. During the session**, unplug the USB cable once when the app is in "both on, controls at rest", and plug it back
in within 5 seconds. The app should reconnect by itself or ask you to, then continue without losing stored captures.

**C7. When the app says the collection is finished:**
1. Export the session ZIP.
2. Press "Test this port" again, then copy the line it prints.

That line must still show `guard=0`.

STOP at any moment if:
- the app shows a transmit-guard message;
- the module's light changes pattern;
- the app asks you for anything that is not a physical action you understand.

## Part D: restore from the radio and check (10 min)

**D1. Restore.**
1. Close the app, then unplug USB, so the radio's power cut resets the module.
2. SYS → SD card → FIRMWARE → `MULTIRES.bin` → **Flash ext. Multi**.

Expected: success.

**Always unplug USB before flashing from the radio.**
- The radio resets the module by cutting its power. USB would keep the module powered.
- Once the radio has been sending frames, the firmware's bootloader check (as in MultiProtocol) has already ended for
  that power-up.

**D2. Check the restore.** With the HDNG model selected, the radio shows the module as in A5 (normal protocol list,
status). Then, if you wish, re-enable internal RF on your normal models.

## Recovery

- **R1. Radio flashing failed or the module does not start:** restore by USB with Flash Multi, as you have done
  before on this module (bootloader `1EAF:0003`, your normal MultiProtocol .bin). Then report.
- **R2. The module enumerates but the app finds no firmware:** unplug USB, power-cycle the radio, and try B3–B5 once.
  Then restore (D1).
- **R3. Anything unexpected about RF** (the radio warns about RF, the light pattern changes, the app shows a guard
  message): switch the module off by powering down the radio, unplug USB, and report. Do not restart the session.

## What to send me

- The outputs of A1 and A2, and photos or notes from A5, B2 and D2.
- The B5 identity line and the C7 identity line.
- The session export ZIP (it includes every raw capture with its hash, the transcript and the firmware counters per
  acquisition).
- Any STOP, with what the screen showed.

## Measurements this session also provides (from Grok's PHY-01–PHY-04, `d497ed3`, without extra bench time)

| Grok item | Where it is measured here |
|---|---|
| PHY-01: cold-plug USB IDs, identity, survey lines through the instrument, usbdrop deltas | B3–B5; the baseline survey in C4.1 (every survey must hold lines, SIM-01); per-acquisition counters in the export |
| PHY-02: silent-air level / noise per channel | the "everything off" survey in C4.1 and its captures |
| PHY-04: bind captured after arm-then-prompt | C4.3 (one trial; the app's automatic follow-up may add one re-bind) |
| PHY-03: miss rate and jitter against the Sonoff | not in this session (needs the Sonoff alongside); optional later |
