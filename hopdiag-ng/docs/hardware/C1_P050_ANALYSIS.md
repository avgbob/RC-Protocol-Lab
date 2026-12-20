# P050: the first physical contributor-recorder run, and the RF discovery correction

Session `P050-20261220-042747` (app 0.5.0-candidate, IRX4 Plus with hdng-rx 0.3.1, SAYZON F-35 stock transmitter) is
kept as a regression fixture under `tests/fixtures/c1_hw_20261219/` with S03 (see its SOURCE.md). The test is
`host/tests/test_c1_hw_p050.py`.

## What went wrong
- **Bind channel hidden by ambient traffic.** Channel 28 was busy with everything switched off: the first baseline,
  the close-range baseline (−22 dBm) and the final baseline. The on-minus-off energy ranking therefore left it out, and
  the XN297 test ran only on channels 79, 34, 8 and 37. All of those 1 Mbit/s captures were empty.
- **Minutes of blind rate search.** About 40 captures followed, with no result.
- **No bind step.** The bind capture belongs to the decoded path, so it never ran.
- **Evidence-only steps on the wrong channel.** They ran on channel 39, the strongest energy of the bound link.
- **The link was there but went unnoticed.** Nine CRC-valid frames of the operational identity `550800b1fd` (A073 3,
  A074 3, A075 2, A084 1) were in those recordings, and nothing re-examined them.

## Channel 39 receptions (offline, no firmware conclusion)
- **Totals:** A073 to A075 hold 255 receptions after the 24-bit preamble sync, all flagged above the nRF24's RPD level.
- **Identity:** 38 carry the link identity's address within 2 bit errors, and 8 close the XN297 CRC.
- **Reading:** this is consistent with two sources. Strong other emitters (Wi-Fi on 2437 MHz) produce preamble matches.
  The F-35 link is received off its own channels, with bit errors.
- **Not shown:** it is not evidence of a firmware defect.

## Correction (host only; firmware 0.3.1 unchanged)
- **XN297Dump AUTO method.**
  - The reference is MULTI `XN297Dump_nrf24l01.ino`: preamble 55 0F 71 as a 3-byte address, CRC off, 32-byte payload.
    It scans channels 0..84 at 5 s each, in the order 1M → 250K → 2M, checks every reception in software, stops at
    the first valid frame, then counts that address on every channel and keeps channels with at least 2/3 of the best
    count.
  - Here: the energy-ranked channels go first as a priority; no channel is ever eliminated. Then every channel 0..84
    is scanned.
  - Pass 1 uses 0.5 s per channel at 1M, 250K and 2M. Pass 2 is bounded: 2 s per channel at 1M and 250K.
  - When an identity is accepted, its ±2 MHz neighbours are captured and the channel with the most frames is used.
  - Acceptance follows the chip-family rule.
- **Bind attempts.** There are 4, alternating transmitter-first and aircraft-first. Every attempt is armed before the
  action. Each aircraft-first attempt also records the receiver alone, with the transmitter off.
- **Link after the bind.** When the energy candidates fail, the same scan runs on the bound link. When the transmitter
  alone could not be decoded at all, the bind is attempted (transmitter first, then aircraft first) and the bound link
  is scanned. A validated identity continues into the normal decoded workflow: membership, guided steps, timing.
- **Evidence recordings re-analysed as they arrive.** Three frames of one identity trigger a scan for it; when it is
  accepted, the session is promoted to the decoded workflow. On P050 this would have happened at A073.
- **Contributor workflow skips the general blind search.** It stays available in the full application.
- **Packaging.** The missing fingerprint database (`hopdiag_fingerprints_db`) is now in the package.

Offline replay of P050 checks the decisions (scan order, promotion point), not the air. Only a physical run shows
whether the scan finds the F-35 on a bench with that Wi-Fi.

## Continuous reception between guided steps (host only)
hdng-rx 0.3.1 runs `rxraw` until `stop`, so the host can keep reading one capture across several stored acquisitions:
- **While the instruction is read.** On a live module, the link channel is recorded for up to 90 s and stored as a
  `pre-action` capture with its own label. It is shown but never counted as the action. That capture is left running.
- **The action.** The action capture (`continue_previous`) goes on reading it, with no stop and no retune, so there is
  no gap. The NOW prompt comes 1 s into it.
- **The step judgement.** Each step is judged on the action capture only. A stick that does not move is "no change",
  whatever the background held.
- **Transmitter alone into the bind.** The transmitter-alone capture also runs on into the first bind capture, so
  reception is armed before the aircraft is switched on.
- **Timestamps.** Every acquisition stores host start and end times. The transcript holds the host time of every line
  and of every operator prompt and answer.
- **Remaining gaps (recorded, not hidden).**
  - Between one guided step's action and the next step's instruction: a stop and a new setup, about 0.2 to 0.5 s.
  - Channel re-checks, scans and energy surveys: these retune.
  - Confirm prompts that change power state: the following survey retunes.
  - USB drops: counted per capture.
- **Simulator limit.** The simulated module runs on its own clock, so continuity is tested over a real-port-like
  transport (`host/tests/test_irx4_continuous.py`), not in the simulator sessions.
