# SAYZON P-51: guided passive capture and prospective evaluation

## For the contributor (no RF knowledge needed)

**Safety first.** Remove the propellers or disconnect the motors before you power the aircraft, and keep them off for
every step. Nothing here transmits from your computer or your capture device; only your own transmitter and aircraft
transmit, as they normally do. Keep the aircraft on the bench.

1. Install and start HOPDIAG-NG (`Start-HOPDIAG-NG.cmd`). Create a collection named after your aircraft, and under
   **Setup** add its controls (for example `throttle` one-way, `aileron`, `elevator`, `rudder` centred).
2. Open the **Contributor checklist** on the collection page. It lists the steps, says which ones are done, and says
   what to capture next.
3. Capture each step with one of the two ways below.
4. When the checklist says **Ready to export**, choose **Prepare contribution (zip)** and send that one file. It holds
   every capture, your step notes, a checksum list, the checklist result and a privacy check. If the privacy check
   lists something (for example a folder path with your name that you typed into a note), look at it before sending.
   Nothing leaves your computer unless you send it.

### Way A: a MULTI-Module with the XN297Dump debug firmware

You need an STM32 MULTI-Module already running a debug build of the MULTI firmware. HOPDIAG-NG does not install or
change it.

- On the radio: protocol **XN297Dump**, sub-protocol **AUTO**.
- On the computer: open the module's USB serial port in a terminal at 115200 baud and save its output to a file.
- One file per step. After each step stop saving, then in HOPDIAG-NG choose **Import a capture dump**, pick the file,
  and choose the step it records (and the control, for a control step).

Before you fly again, put your normal firmware back, as for any debug build.

### Way B: a receive-only capture device

A Sonoff ZBDongle-P running the mpm-v2 bench firmware (installing it is a separate step you approve). The IRX4 receive
firmware is **not** offered to contributors: it has not been validated on hardware.

- Choose **New capture session**, then the device. HOPDIAG-NG asks before it opens the port, only listens, and prompts
  each step.

### The steps

| Step | What you do | Required |
|---|---|---|
| Transmitter on, aircraft off | transmitter ON alone, 60 s | yes |
| Power the aircraft and let it bind | aircraft ON (propellers off), keep recording 30 s after it binds | yes |
| Bound, all controls at rest | do not touch anything for 60 s | yes |
| One control at a time | each control: end of travel 10 s, rest 10 s, other end 10 s, rest; one control per file | yes, per control |
| Switches and buttons | each once, 5 s apart | optional |
| Transmitter off, aircraft on | 30 s | optional |

The checklist decides "enough" from what the analysis found in your files: frames per step (at least 30), packets on
at least 3 channels, a measured packet timing, and every file intact. It never uses what the aircraft is supposed to
be.

## For the analysis (prospective evaluation)

The P-51 is kept as an **independent** case. Its captures are not used to develop or tune anything before this
protocol's comparison is published.

1. **Validated before distribution** on the existing F35 recordings (`host/tests/test_contributor_readiness.py`):
   the checklist reports missing steps and the next captures for both ways, never calls a collection sufficient while
   a required step, the channel coverage, the timing or the integrity is missing, works with the hypothesis layer
   disabled (it reads no protocol knowledge), and its export carries the captures, annotations and checksums. A
   guided instrument session (simulated) fills the same steps.
2. **Registered expectations**: `P51_PREREGISTRATION.json`,
   SHA-256 `e431faca95c99ba8d7ac92c674352f17f5fade27c8acb1fc626d00ce04e12f54`, written before any P-51 capture
   exists. It states what the F35 recordings predict (XN297 frames, 250 kbit/s, 9-byte payload, 8-byte bind frames,
   shortest recurring interval about 3,950 µs, 5-byte address) and two alternatives. Known-protocol assumptions (F35,
   SGF22) are only in that file, never in the discovery, readiness or hypothesis code.
3. **Order on arrival**: verify the export's checksums; import; freeze the blind findings and hypotheses (their hashes
   are recorded); only then compare with the registration and report each hypothesis as supported, contradicted or
   undecided with the captures that decide it.
4. **What would be a failure of the method**: a database protocol named for the P-51 without an observed structural
   support (naming SGF22 because the F35 resembles it is not allowed), or a collection called sufficient that later
   proves to miss a required step.
