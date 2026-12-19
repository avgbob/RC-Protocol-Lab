# Hardware validation checklist (operator steps)

Nothing here has been done. Every step needs your equipment and your decision. Flashing is your action; the
application never flashes.

**Before you start**

- Firmware file: `firmware\irx4_rx\bin\hdng-rx-irx4plus-0.2.0-candidate-UNTESTED.bin`
  SHA-256 `4287b5e85ae81353ed1dde3c8ca8003049780328fa77f639b4bd020a9a9103e8`
- Keep the firmware file you normally fly with at hand. Restoring it afterwards is the same flashing step.
- The image is built for the module's USB bootloader, like the HOPDIAG 3.4.1 USB builds. Flash it the way you
  flashed those.
- **Risk to know:** this is not MULTI-Module firmware. The radio will show no module while it is installed. Getting
  back into the bootloader over USB relies on the board package's USB serial code, which is included but untested in
  this image. If the module does not re-enter the bootloader by USB, use the bootloader's power-on window or the
  BOOT0 / serial method.
- The board package appends a signature (`multi-x000000fd-00000000`) to every image. A flashing tool may read it as
  an unusual MULTI-Module build.

| # | Step | Pass | If it fails |
|---|---|---|---|
| H1 | `Get-FileHash` of the firmware file | equals the SHA-256 above | do not flash |
| H2 | Flash the file (your action) | module light: two short flashes every 2 s | restore your normal firmware; report |
| H3 | Radio on with the module in the bay (optional) | radio shows no external module | stop: report what the radio shows |
| H4 | Application → New capture session → IRX4 module → Look for ports → Test this port | "Receive-only firmware found", all four chips "yes" | note which chip says NO |
| H5 | Session with **everything off** (answer the prompts, transmitter stays off, Stop after the first survey) | a channel activity chart; Wi-Fi visible if present | note the outcome class of capture A001 |
| H6 | Second receiver check: any 2.4 GHz receiver or the ZBDongle-P on a quiet channel while H5 runs (optional) | sees nothing from the module | **stop and report: this would be a safety failure** |
| H7 | Session with the KF8XX stock transmitter (known answer: 250 kbit/s, ch 50/52, address E6E7E7E7E7), propellers removed | rate 250000, a check validated, frames on ch 50 or 52 | export the collection and send it |
| H8 | In H7 results open one frames capture | timestamps about 5.0 ms apart (stock period); note the spread | the spread is the instrument's timing accuracy |
| H7b | In the H7 results look for the finding `a7105_check` | "second chip: the A7105 ... the sync matches over all 32 bits" | an unresolved result is neutral: note the capture counts it reports |
| H8b | Session with an XN297 transmitter you own (the F35 stock transmitter), aircraft unpowered | findings `fast_family` and `fast_framing`: XN297 frames at 1 Mbit/s with address candidates | export and send; note whether the 1 Mbit/s captures show any lines at all |
| H9 | Unplug the USB cable during a capture, plug in, Retry | session continues; no capture lost | note what the page shows |
| H10 | Restore your normal firmware (your action) | radio lists the module again | use the fallback flashing method |

What each result tells us: H4 → SPI and chip presence; H5 → CC2500 RSSI path and antenna switch; H6 → receive-only
on air; H7 → carrier-sense capture, host correlator, chip-sync capture; H7b → A7105 receive path; H8 → timestamp accuracy;
H8b → nRF24L01 receive path and the XN297 preamble capture; H9 → recovery.

Send back: the collection export zip (it contains the transcript of every command and answer) and the pass/fail
column. Until H4 to H8 pass, every IRX4 statement in this candidate stays "not hardware-validated".
