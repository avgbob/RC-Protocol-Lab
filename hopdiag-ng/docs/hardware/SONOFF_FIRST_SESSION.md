# First physical Sonoff (MPM-v2 bench) collection session: acceptance workflow

**Status: prepared, not run.** Each step marked **APPROVAL** needs the operator's explicit go for that step. Nothing
here flashes firmware. Nothing here makes HOPDIAG-NG transmit: the dongle receives only (the adapter refuses every
transmit command). The transmitter under study is the operator's own, operated normally by the operator.

This is the shortest path to a first live collection: the dongle already runs the mpm-v2 bench firmware (it recorded
the 18 Dec corpus), the host files are included with the application (pinned `cb6da60`, no checkout, no `pip`), and
the collection workflow is the same one already tested on the emulator and on the 18 Dec recordings.

## Before starting

- The aircraft's motors are physically disconnected.
- The IRX4 module is unplugged from the PC, or its radio is off. It runs HOPDIAG 3.4.1, the F35 transmit
  diagnostic, which transmits whenever the radio drives it.
- HOPDIAG-NG Collections 0.3.2-candidate or later is unzipped into a new folder.

## Steps

| # | Step | Operator does | Application does | Pass | Stop if |
|---|---|---|---|---|---|
| 1 | Hardware check (no port opened) | Plug in only the dongle. Start the application, open **Hardware check**, press **Check attached devices** | Lists ports from the device list; saves `hardware-checks/hwdiag-*.json` | One port with USB ID `10C4:EA60`, driver working, shown as a Sonoff ZBDongle-P candidate | No such port, or a driver problem: install the CP210x driver and repeat. Do not continue with an unidentified port |
| 2 | **APPROVAL A**: identify the dongle | Approve opening that one port. On the dongle's port, step 1 (listen) may show the bench ready line if the port open restarts it (its RTS drives the chip reset) | Listens without sending; then the session start sends `info` | `info` answers `bench=1 sniffer=13 dev=cc2652p`. The session records it under `instrument_identity.bench_reported` | Any other answer: stop. Do not try other tools on the port |
| 3 | **APPROVAL B**: live collection | Create a collection (declare the controls, e.g. throttle and steering). **New capture session**, instrument **MPM-v2 bench**, port from step 1, confirm the checklist item. Follow each prompt: transmitter off, on, receiver on (bind), sticks at rest and as asked | Runs discovery with the bench. Every capture is stored read-only with its instrument and provenance `LIVE-UNVALIDATED` | The session finishes. `Verify hashes` passes. The transcript holds only receive and survey commands (`stop info preset phy ch sync rxraw rssiscan rssitrace chplan`) | The page reports an error: the session stops; nothing switches to another instrument. Export the collection and send it for diagnosis |
| 4 | Review | Open the results page; export the collection (zip) | Blind result frozen and hashed; hypotheses and next experiment shown | See the acceptance table below | — |

## Acceptance (this transmitter, the one recorded on 18 Dec)

The 18 Dec recordings of the same link are the reference. They were made with the earlier command-line tools, and
the engine was developed on them, so agreement is a consistency check of the live path, not an independent test.

| Property | 18 Dec reference (RECORDED) | Live session must show |
|---|---|---|
| Bit rate | 250 000 bit/s | the same, MEASURED |
| Framing | TI FEC + PN9, 30-byte coded / 15-byte block, CCITT check | the same, DERIVED |
| Primary link channel | 52 | the same channel among the link channels |
| Control bytes | throttle byte 5, steering byte 8 | the same bytes, or the report says why not |
| Provenance | RECORDED | LIVE-UNVALIDATED on every finding (HARDWARE-VALIDATED only after this acceptance is signed) |
| Instrument | recorded corpus | `MPM-v2 bench`, with the bench's own `info` line |

A difference is reported as found, not tuned away. If all rows agree, the Sonoff path through the application may
be marked hardware-validated for these operations only (250 kbit/s raw capture after a sync, energy survey, energy
trace), with the session export as evidence.

## What this does not validate

The IRX4 receive-only firmware, the IRX4 USB path, any other bit rate or framing, and the Windows installation beyond
this one PC.
