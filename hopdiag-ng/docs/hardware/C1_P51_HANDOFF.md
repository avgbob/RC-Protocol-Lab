# SAYZON P-51 contributor sessions: handoff (20 Dec 2026)

Fixtures (immutable, byte-exact, checksummed): `tests/fixtures/c1_hw_20261219/P51-R1-20261220-100101/` and
`P51-R2-20261220-105630/`. Test: `host/tests/test_c1_hw_p51.py` (offline). Independent analysis of the same two exports:
`docs/hardware/P51_CAPTURE_DATAMINING_20261220.md` (kept verbatim as provided).

Status: a new **physical protocol-family validation case** for the sgf22-v13-identity model. It is **not** a held-out
set: both sessions were inspected while this analysis and the test were written. The bind-compatibility investigation
(V13 / P-51) belongs to Codex; nothing here changes TX firmware or the V13 state machine.

## Established (both sources agree)
- Bind address c7953cbba5 on ch 28 (same as the F-35); A0 `a0090b8100080014`, A1 `a100000000080014`; identity 08 00 14;
  link address 550800148f (CRC8 rule of V13).
- Channel membership {21, 52, 36, 68}: predicted from the A1 payload or the address alone; confirmed on the air by the
  recorder in both runs (60-78 control frames per channel per second).
- Traversal order 21 -> 52 -> 36 -> 68: **timestamp evidence** in the data-mining report (byte-0 counter alignment,
  877/1048 and 898/1010 phase matches; next best order 712 and 670), equal to the model's separate
  `traversal_order_hypothesis` (s & 3). The recorder itself did not establish it: its `hop_timing` finding still says
  "hop channels found: 0", so the order stays an analysis result, not a recorder result.
- Operating slot about 3980 us (instrument clock, uncalibrated); byte-0 counter 0..14 per tour, two packets per channel;
  PID follows the slot.
- Controls (zero-based bytes): throttle 1, rudder 2, elevator 3, aileron 4, 3-position switch 5 (10/14/18). The test
  checks these as MEASURED in run 2, and aileron 4 / rudder 2 in run 1.
- Byte 6 00 -> 20 latched after a long shoulder press, coupled with byte-0 bit 7 (report section 4). Trims change bytes
  7 and 8; packing and meaning unresolved.
- Short replies (0 and 1 byte, d0/e0) about 490 us after control frames, mostly on ch 21. Direction inferred, not proven.
- Bind handshake detail (empty ack after A0, six-byte 51 response after A1; stock keeps sending A0 after the first
  observed empty reply): report section 3. For Codex; not acted on here.

## Defects in the recorder (open; not fixed in this commit)
1. **Action windows longer than requested.** Requested 6 s (8/10 s on retries); the on-device RF timestamp span of action
   captures has a median of 18.7 s (run 1) and 15.5 s (run 2), up to 73 s. The host-side duration of the action segment
   is about 6.3 s, so the extra span comes from the continuous capture (`keep_running` pre-action segment, then
   `continue_previous`) being merged into the action recording. Long runs of neutral frames before the held position
   follow. Cause not yet pinned to a line of code.
2. **USB output loss.** Every action capture records `lines_lost: True` with usbdrop bytes (for example 47,790 and 28,890
   in the first action capture of each run); totals 2,531,430 (run 1) and 1,452,420 (run 2) bytes per the report. The
   module's usbdrop counter read 2,531,474 at the start of run 2. FIFO overflows and firmware discards are 0: the loss is
   on the USB output side.
3. **Verdicts ignore the loss.** Those same captures were judged "Good recording" (and the incomplete elevator/throttle in
   run 1 "insufficient"/"partial") without taking `lines_lost` or the extended window into account. Run 1's incomplete
   steps must therefore **not** be put down to the contributor or to the mode-1 wording until defects 1 and 2 are
   investigated. (Mode-specific stick wording is still a separate, smaller issue.)
4. **Channels from counts alone.** CRC-valid link frames appear on ch 20, 37 and 53, at the phase of a neighbouring hop
   (report section 1); the recorder lists them as link channels. Channel choice should use phase agreement, address and
   frame class, with short replies kept separate.
5. `hop_timing` does not use the confirmed family channels, so the packet period and order are not established by the
   recorder.

Suggested next step (not started): a deterministic regression from these two fixtures for defects 1-3 (window span vs
request, `lines_lost` reflected in the verdict), then re-evaluate the stored sessions offline. No new contributor run
is needed for that.

## Reconciliation with my earlier summary in chat
- I called the run-1 problems "likely the recorder's wording" for mode 1. **Withdrawn** as a conclusion: the capture
  window and USB-loss defects are the first things to examine.
- I said hop order was still open: the timestamp analysis now supports 21, 52, 36, 68 (analysis evidence, above).
- "Byte 1 moved during aileron" (shared right stick on mode 1): still only a possibility; with the extended windows it
  could equally come from frames outside the intended hold.
- Counts differ slightly between my re-analysis (held-frame tables) and the report (all CRC-valid records): different
  scopes, no contradiction found.
