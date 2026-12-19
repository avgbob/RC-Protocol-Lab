# HOPDIAG-NG 0.4.0-candidate: user guide

HOPDIAG-NG Collections listens to an unfamiliar 2.4 GHz radio-control transmitter with an iRangeX IRX4 Plus 4-in-1 module
and works out as much of its radio link as the module and the captures allow. It runs on your computer only. It cannot
transmit, bind, replay or control a model.

**Status of this candidate:** the application, the simulation and the replay of earlier captures work and are tested. The
path through a real IRX4 module has been compiled and simulated but **has not been run on hardware**. See
`HARDWARE_VALIDATION_CHECKLIST.md` before you rely on it.

## 1. Install and start (Windows)

1. Install Python 3.10 to 3.13 from python.org (tick "Add python.exe to PATH").
2. Unzip the package anywhere, for example `C:\HOPDIAG-NG`.
3. Double-click `Start-HOPDIAG-NG.cmd`. A browser page opens at `http://127.0.0.1:8765`. Keep the black window open;
   closing it stops the application.

Only for a real module, once: `py -m pip install pyserial`.

Details and checks: `INSTALL_WINDOWS.md`.

## 2. Try it without hardware

On the first page choose **Try it with a simulated transmitter**, then **Start session**. The application asks you
for each physical step ("Transmitter ON", "Move THROTTLE to FULL and hold it"). In the simulation, choosing **Done**
performs the step. The session takes about a minute and ends on the results page.

## 3. Collections and sessions

- A **collection** is one investigation. It holds the setup, the sessions, the raw captures, your notes, the analyses
  and the exports. You can rename, archive and export a collection. There is no delete in this candidate; remove the
  folder yourself if you want it gone.
- A **session** is one guided run of captures on one instrument. Sessions never share captures or a time line.
- A **capture** is written once, made read-only and hashed. Nothing in the application can change one. **Check
  capture hashes** on the collection page recomputes every hash.
- **Notes** are stored beside the captures and never change them.
- Collections live in `Documents\HOPDIAG-NG Collections` unless you start with `--root <folder>`.

- **Import** on the first page takes an export zip from another computer. Its checksums are verified and it never
  overwrites a collection you already have.
- In a capture's window, **Compare frames with capture** shows byte by byte what differs between two captures.

## 4. Before any device: Hardware check

Double-click **Check-Hardware.cmd**, or choose **Hardware check** in the application. It lists every serial port
with its USB identity and driver and says which ones look like an IRX4 module or a Sonoff dongle. **It opens no port**
and sends nothing. The report is saved in your Collections folder under `hardware-checks`.

Identifying the firmware on a port is a separate step that you approve by typing `I approve opening <port>`. It first
only listens; it sends one `info` question only if nothing identified itself. The answer is one of:

- **RECEIVE-ONLY**: the HOPDIAG-NG receive-only firmware reported itself. Only this can be used for a session.
- **TRANSMIT-CAPABLE**: firmware that can transmit (for example HOPDIAG 3.4.1, or the MPM-v2 bench). Not used as a
  receive-only instrument; the MPM-v2 bench is used only through its own receive-only commands.
- **UNIDENTIFIED**: nothing proved what runs there. Treated as able to transmit.

Opening a port can restart some devices (a Sonoff dongle's reset line is wired to the USB adapter). That is why the
check never opens one.

## 5. A session with the module

1. Put the receive-only firmware on the module (operator step, see the checklist). Its light then flashes twice
   every two seconds.
2. Connect the module's own USB socket to the computer. It does not need to sit in a radio.
3. In a collection choose **New capture session**, **IRX4 module**, **Look for ports**, **Test this port**. The test
   must report "Receive-only firmware found". Any other device is refused.
4. Confirm the three checklist items and start.
5. Follow the prompts. Keep the studied transmitter about a metre from the module unless a prompt says otherwise.

**Pause** takes effect before the next capture. **Stop and keep results** ends the session and analyses what was
captured. If the module stops answering, check the cable and choose **Retry**; nothing captured is lost. A stopped or
interrupted session can be **resumed** from its results page: its stored captures answer first, then capturing
continues.

### 5a. The optional MPM-v2 bench

If you have the earlier bench (a Sonoff ZBDongle-P running the mpm-v2 firmware), you can choose **MPM-v2 bench** as
the instrument of a session instead of the IRX4. It is optional; the IRX4 remains the product's instrument.

1. The mpm-v2 host files it needs (commit `cb6da60`) are included. A checkout is needed only if you want to use a
   different one (type its folder in the wizard). The dongle itself must already run the mpm-v2 bench firmware.
2. Choose **New capture session**, **MPM-v2 bench**. The wizard shows what the bench can and cannot do before
   anything starts. Type its serial port (for example `COM5`) and confirm the checklist item.
3. Follow the prompts as with the module.

The application sends the bench only receive and survey commands; the adapter refuses anything that transmits. If the
bench cannot be opened or stops answering, the session stops with the reason. It never switches to the IRX4 or to the
simulation, and an IRX4 session never switches to the bench. Each capture record names its instrument, and the results
page says which instrument made the session. The IRX4-only steps (A7105 cross-check, XN297 preamble capture through the
module's chip routing) are not run on the bench, and the proposed next experiment is limited to what the bench can do.

## 6. Reading the results

Every statement carries one label:

| Label | Meaning |
|---|---|
| MEASURED | read directly from captures |
| DERIVED | computed from measured values |
| INFERRED | plausible, not proven |
| UNRESOLVED | still open |

Under each statement are the captures it rests on. Selecting one shows the request, the commands sent, the raw lines
and the hashes. **Next best capture** says what to capture next, what you would have to do, how long it takes, what
uncertainty it reduces and what result would change the analysis.

Above the evidence label, every statement carries where it comes from: **SIMULATED** (simulator, or the MPM-v2
bench emulator), **RECORDED** (replay or an imported file), **LIVE-UNVALIDATED** (the IRX4 module or the MPM-v2 bench,
through a path not yet validated on hardware).

**Hypotheses** compare the frozen result with the protocol database built from the MultiProtocol source, feature by
feature: bit rate, frame length, sync word, frame check, whitening, FEC, radio chip, channels, packet period, bind
channels. For each protocol and feature the page says support, contradiction or unknown (the database has no
confirmed value, which counts for nothing). A protocol is **named** only when nothing contradicts it and it is
supported on at least two features, one of them distinctive (bit rate, chip family and frame length within a byte do
not count as distinctive). Otherwise the page says **No protocol named** and why. The alternative that the transmitter
uses a protocol **not in the database** is always listed. The proposed experiment is the one whose possible outcomes
would separate the named candidates from each other and from that alternative, with what each outcome would mean.

**Similarity to known protocols** is a comparison made after the blind result is frozen. A high rank is not a
confirmation.

### Continue investigating: collect missing evidence

When the protocol description still has open questions, the transmitter side lists the captures that would answer
them in a `.json` file. On a finished session's page, open that file under **Continue investigating**. The page shows,
in plain words, what HOPDIAG-NG will collect, what you will be asked to do, and what it cannot collect with this
instrument and why. **Collect this evidence** starts a new session: the earlier session's captures are reused as they
are (the earlier session is not changed), only the missing captures are made, and a new result is written. Its
finding "followup_evidence" says, for each open question, which capture answered it.

### Protocol assessment (offline)

On a session's page, **Protocol assessment** compares the session's frozen result with a transmitter profile you
choose and lists what is still missing, in plain words. It runs on this computer only: it never transmits and never
arms anything. **Collect the missing evidence** shows which items HOPDIAG-NG can observe with the session's instrument
and which it will not try, with the reason (for example, what the aircraft does when the link is lost cannot be seen
by a receiver). After the follow-up session, open its page and choose **Assess** again: the table shows, for each open
question, whether data was collected and whether the question now has a new finding. **Collecting data is not the
same as answering the question**, and every new finding still needs your review; nothing is confirmed automatically.

Reviewing the exact handoff and running the offline simulation are under **Review and offline simulation**. The
simulation is available only when the application is started with `--unit-host <path>` to a locally built simulator.

**Contradictions.** When a later observation shows that an earlier one does not hold (for example the bind-stage
settings do not describe the link that follows), the result lists it as contradicted, with the capture that shows it.

**Control fields.** Besides whole bytes, the result describes how each control is encoded (bits, width, byte order,
sign, inversion). "REPRODUCED" means the control was moved away and back and gave the same value again; "FOLLOWS"
means the value follows the control but was not repeated. When a control's byte is known but its encoding is not
explained, the result says so and asks for more held positions.

## 7. Privacy

No account, no upload, no telemetry. The page talks only to the application on your own computer. An export is a zip
inside the collection folder; it goes nowhere unless you copy it.

## 8. Diagnostics (PowerShell)

```powershell
cd C:\HOPDIAG-NG
py app\hdng_app.py --self-test          # whole workflow on the simulation; prints SELF-TEST PASSED
py app\hdng_app.py --http-port 8777     # if port 8765 is taken
py app\hdng_app.py --root D:\rc-data    # other data folder
py host\irx4\hwdiag.py                  # hardware check from the command line (opens no port)
```
