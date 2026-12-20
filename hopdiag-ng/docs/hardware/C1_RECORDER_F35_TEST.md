# Contributor recorder: F35 end-to-end test before distribution

Package: `SAYZON-Recorder-0.5.2-candidate.zip` (frame classes, hop inventory and family-model prediction after P051; see C1_P051_ANALYSIS.md). Receive-only: nothing in the package transmits.
The IRX4 Plus already runs hdng-rx 0.3.1 (the same `HDNG031.bin`, SHA-256 `d852e201…0790`), so part 1 of
README.html is only checked, not repeated.

## Set-up
1. Unzip the package to a new folder. Run `firmware\Check-Firmware.cmd`: it must print **OK**.
2. Radio: Q X7, HDNG model (internal RF OFF, external MULTI). USB into the IRX4 itself. F35 propellers off.
3. Double-click `Start-Recorder.cmd`. In the page: choose COM4, **Check the module** (expect receive-only hdng-rx 0.3.1),
   tick both boxes, aircraft "SAYZON F-35 (validation)", **Start**.

Leave the bench Wi-Fi as it was for P050: the run must find the transmitter despite it. Expect the "Transmitter only"
step to take longer if the first channels are empty: the recorder then listens on every channel (up to a few minutes).
Bind prompts may come up to four times, alternating "transmitter first" and "aircraft first"; do exactly what each says.

## During the run
Follow the box at the top. Prompts with a 5-second countdown start by themselves; the green **NOW** text is the moment to
act (the recording is already running). Bind with the stock procedure when it says BIND NOW, including the throttle blip.

**Deliberate inadequate recording (required):** at the ELEVATOR step, for its second position (all the way BACK), do NOT
move the stick when the page says NOW. Expected: that recording is judged "did not move the frames", the page shows one
corrective instruction with **Record again** / **Continue**, and the Elevator card shows the position as insufficient.
Press **Record again** and this time move the stick: the card must then show both positions complete.

All other steps: do them properly. Optional steps: record the 3-position switch, the shoulder button (short), the four
trims; skip the long press unless the F35 manual gives it a function; skip "other".

## What the recorder must rediscover by itself (nothing about the F35 is given to it)
- the bind identity c7953cbba5 and payload A0 09 0B 81 00 08 00 B1 on the bind channel (scan);
- the operational address 550800b1fd after the bind;
- the family model's prediction from the bind payload (channels 12, 27, 42, 57) CONFIRMED by reception, or, if not
  confirmed, the full hop inventory;
- the guided steps on the channel with the most strong control frames (9-byte class), not the channel with the most
  short frames.

## Pass criteria
- The Transmitter only and Bind steps are complete (the bind was seen), the link step complete.
- Throttle, Elevator, Rudder, Aileron cards: **✓ complete** (every position complete).
- The deliberate elevator fault was caught before the next step, with the corrective instruction.
- The final message says all required steps are recorded.
- **Save the contribution file** produces one .zip in Downloads.

Send back the .zip and a screenshot of the finished page. If anything else fails, save the file anyway (it is marked
partial) and send it with the page's Terminal text.

## Afterwards
Restore F35_V11_AETR.bin (`E:\FIRMWARE\MULTIRES.bin`) with Flash ext. Multi when you are done, as in RESTORE-FIRMWARE.html.
