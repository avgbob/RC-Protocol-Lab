# P051 (0.5.1 physical session): corrected analysis

Session `S01-20261220-053251`. The export (`…-export-20261220-055729.zip`, SHA-256 `d0566440…797b`) is kept byte-exact
as fixture `tests/fixtures/c1_hw_20261219/P051-20261220-053251`. All 341 manifest entries verify, and no file names the
user, so nothing was redacted. The session's own analysis is unchanged. The new analysis is separate:
`tools/reanalyse_xn297_session.py` produces it, and its output is in `C1_P051_REANALYSIS.md`. The regression is
`host/tests/test_c1_hw_p051.py`.

## Bind and identity
- **Found automatically.** The XN297 scan found the transmitter alone on ch 28 after 35 captures, at address
  `c7953cbba5`, sending payload `A0 09 0B 81 00 08 00 B1`. No F-35 value was supplied.
- **Bind on the second attempt.** The aircraft-first attempt (A051) holds, in order: A0 ×1, A1
  `A1 00 00 00 00 08 00 B1` ×4, `50 00 00 08 00 B1`, `51 00 00 08 00 B1`, then the first frames of the new identity
  `550800b1fd`: `9C 01 80 80 7F 10 00 10 42` and `80 01 80 80 7F 18 00 10 42`. The first, transmitter-first attempt
  did not see the bind.
- **Agrees with earlier research.** Both addresses match the earlier F-35 work, which is used as a comparison only.

## Frame classes of `550800b1fd` (all 155 raw captures)
- **Three classes:** 9-byte frames 518 (228 distinct payloads), 1-byte 2166 (9 distinct), 0-byte 1801 (1 distinct).
- **Operational class.** By the engine's rule (most distinct payloads), the 9-byte class is the control class. The
  0- and 1-byte frames are kept as their own observations; where they come from is not established.
- **Where the short frames are.** They appear almost only on ch 57, together with very few 9-byte frames. S03's ch 27
  shows the same mixture.

## Why there were so few frames: evidence for each explanation
- **Wrong channels (strongly supported).** In the link phases, the module never listened on ch 12, 27 or 42.
  - The energy candidates were 83, 49, 79 and 71. Membership then tested those plus some neighbours.
  - The guided steps used ch 57, because the 1-byte and 0-byte frames were counted as identity frames, and ch 28.
  - On the SAME settings, S03 shows the same picture: ch 57 gave 0.5 control frames/s and ch 28 gave 0.05/s, while
    ch 12 gave 52.5/s and ch 27 gave 19/s. In P051, ch 57 gave about 1/s, as in S03.
  - So the low counts match listening on poor channels, not a weaker receiver.
- **The receiver or firmware degraded (not supported).**
  - The settings are identical: nRF24 chip, nrf1m preset, sync `710f55`, `rxraw 32 75`, no CRC, 32-byte payload.
  - The USB drop counter stayed at 44 from power-on. The module's discard counter only changed during the 250 kbit/s
    CC2500 tests at 174–187 s. The guard stayed 0 and there were no FIFO overflows.
  - None of this proves that every packet reached the module. But nothing points to the receive path.
- **Continuous reception lost frames (not supported).** The 2 s membership captures used the old stop/start sequence
  and show the same low rates on the same channels.
- **Distance or orientation (cannot be judged offline).** At each step the operator was asked to keep about 1 m. The
  1-byte and 0-byte frames, which may come from the aircraft, are received well on ch 57. That says nothing about the
  transmitter's own level there. Only a controlled test can separate this.

## Control positions (9-byte frames, held = from 1.5 s after the NOW prompt)
- **Contributor action, judged per recording.** In most recordings the expected byte leaves its rest value after NOW.
  The early frames hold the rest value (transition), and the held frames hold endpoint or intermediate values. So the
  contributor did act. The guided step judged "no change" because the movement check compared 0–1 byte payloads; that
  bug is fixed.
- **Byte 4 (aileron).** Rest `7F`, left `01` (15 of 17 held frames), right `FF`. MEASURED: both endpoints are held.
- **Byte 3 (elevator).** Rest `80`; held frames of the back position show `FF` and `01`. INFERRED. Which direction is
  which cannot be decided from these few frames: 11 held frames, both endpoints present.
- **Byte 2 (rudder).** Rest `80`, left `FF`. The right position shows mixed values. INFERRED.
- **Byte 1 (throttle).** Rest `01`; held frames rise to `25`–`9D` at half. Full has no held frame. UNRESOLVED: too few
  frames.
- **Byte 5.**
  - Its value at rest was `14`, during most of the stick steps `18`, and during the three-position switch steps
    `10`/`14`/`18`.
  - It is a state byte that the switch probably sets.
  - It is NOT attributed to the sticks. The switch positions do not map to one value each in these few frames.
- **Mixed values within one position.** These come from frames before NOW, the movement into position, retries made
  after the wrong "no change" verdicts, and the very few held frames per recording (1–20). They are kept as raw
  evidence and labelled transition, not discarded.

## Corrections made (no F-35 value in the engine or the recorder)
- **One frame-class rule everywhere** (`engine.operational_class`): the payload length with the most distinct
  payloads, not a fixed size and not the longest. It is used for capture quality, step frames, movement, channel
  re-check, membership ranking, identity corroboration, short frames, timing and contributor readiness. The other
  classes are counted apart.
- **Hop inventory over every channel 0..84** once the link identity is known, the second phase of XN297Dump AUTO. It
  counts operational-class frames per channel and keeps channels at ≥ 2/3 of the best, or ≥ 3 frames. Membership then
  starts from those channels instead of the energy candidates.
- **Regressions.**
  - `test_frame_classes`: unit checks, plus a simulated channel full of short frames that must not win.
  - `test_c1_hw_p051`: by all frames ch 57 wins; by the operational class ch 26 wins, 12 frames against 1. Aileron is
    attributed to byte 4.

## Remaining questions
- Whether the corrected inventory finds the good link channels on the bench (12, 27 and 42 in the earlier research).
  Offline replay cannot show this.
- The origin of the 0- and 1-byte frames, and why only ch 57 carries them.
- Throttle full and elevator direction: too few held frames.
- What byte 5 means for each switch position.

## Smallest next physical step
Run the receive-only diagnostic `HDNG-RX-Diagnostic-0.3.1` (tools/rx_diag.py, about 5 minutes, firmware unchanged):
- **Inventory:** every channel at 0.5 s, frames counted by class.
- **Comparisons:** conventional against continuous reception, and 1 m against 30 cm, on the inventory's best channels
  plus the channels given on the command line.

It tells whether the low rates come from channel choice or from reception. No guided recording is needed for this.
