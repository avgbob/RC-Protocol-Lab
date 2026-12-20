# P-51 / V13 bind experiment (bench only)

This directory is separate from HOPDIAG-NG. The production F35 firmware is unchanged. Source is the V13 SGF22 file at `6a9cb5a7d3ac3492a857e80bd26a43d5c197c3c3`; that file is byte-identical to the SGF22 file at `0030585a9302fcad39c986c70af89b88bbd3eb58`. USB output uses the nonblocking ring and passive Windows recorder pattern from archived HOPDIAG 3.4.1. The three binary variants are selected at compile time.

## What the evidence establishes

Authoritative P-51 evidence: `avgbob/RC-Protocol-Lab`, commit `63c8ff0a5a84cc9e3244033c80766387421e1546`, fixtures `P51-R1-20261220-100101` and `P51-R2-20261220-105630`, `hopdiag-ng/docs/hardware/P51_CAPTURE_DATAMINING_20261220.md` and `C1_P51_HANDOFF.md`. The two recordings contain 66,339 CRC-valid operational packets. Stock ID `08 00 14`, address `55 08 00 14 8F`, and traversal 21, 52, 36, 68 agree with V13. Primary controls, sequence, PID and nominal timing agree. The user reports no bind, no beeps, no throttle response and slow LED flashing even after the throttle blip.

The stock trace contains an empty reply about 480 us after A0, then two more observed A0 slots, then A1. V13 accepts the first CRC-valid empty reply it sees and switches to A1 at its next callback. The trace cannot prove that the first observed empty reply was the stock transmitter's decisive acknowledgement. V13 sends 14 A1 frames without entering RX mode; a six-byte `51 00 00 08 00 14` reply occurred during stock confirmation. Historical F35 captures also contain 50/51 replies. Neither observation proves that P-51 needs a different A0 count or an acknowledgement of A1. The V13 flight packet and hop formulas fit the captured identity. No failed-MULTI RF trace or contributor binary was available, so the physical failure point cannot be established offline.

The earlier three exports with P-51 in the filename are not used as P-51 evidence. `042747` has no established decoded operational identity; `053251` and `071813` decode as F35 identity `08 00 B1`, address `55 08 00 B1 FD`, not the contributor's `08 00 14`. Filename alone is not RF provenance.

## Candidate to test

**`dist/P51_V13_STOCK_ID_AETR.bin`** is the one contributor test candidate. It uses stock identity `08 00 14` in V13's existing identity generation, leaving A0 recognition, A0-to-A1 transition, 14 A1 frames, flight timing, flight packet and radio configuration as V13. The CRC8 and hops are derived normally, giving `8F` and 21/52/36/68. This tests whether the P-51 receiver requires its stock identity, a plausible property not established for this receiver. F35 receiver experiments accepted custom identities, which limits the hypothesis but does not settle P-51 behavior.

`P51_V13_GENERATED_AETR.bin` logs V13's generated identity with the same USB instrumentation and is a comparison build. `P51_V13_CONFIRM_LISTEN_AETR.bin` independently opens a 700-us RX window after each A1 and decodes up to six bytes, including possible 50/51 replies. It retains generated identity and is **not the first contributor test**. Listening changes radio state and may affect binding; use it only to distinguish an A1 response if the first test leaves ambiguity. No A0 continuation variant was prepared because the captured empty reply may not be the one that triggered stock A1. The fixed-ID experiment is one RF change; the logger itself also adds CPU/USB activity, so it is a bench diagnostic, not a flight release.

## Build and flashing

On Windows with Python 3, Arduino CLI, `multi4in1:STM32F1` 1.3.1 and xpack ARM GCC 8.3.1-1.4 installed:

```powershell
py p51-v13/build.py stock-id --checkout C:\path\to\DIY-Multiprotocol-TX-Module --board C:\Users\you\AppData\Local\Arduino15\packages\multi4in1\hardware\STM32F1\1.3.1
```

The checkout must contain commit `6a9cb5a7`. The script archives that commit, verifies the source SHA-256, applies the isolated SGF22 diagnostic file, enables AETR/native USB and the archived HOPDIAG protocol selection, then compiles and invokes the board package's `do_version` signature tool. Arduino CLI 1.x omits the preprocessing file expected by the old board hook; the script generates it with the same ARM compiler before invoking the hook. It asserts the 24-byte EdgeTX/Multi signature `multi-x00001b81-01030477` and flash size under 128 KiB. The signature's board, channel order, telemetry and bootloader bits match the archived HOPDIAG341 USB diagnostic. A second build of the stock-ID candidate produced the same SHA-256. The manifest in `dist/stock-id.json` records the full hash and source commit.

Copy **only the selected `.bin`** to the radio SD card and use EdgeTX `Flash external module`, as for the archived HOPDIAG USB build. Select MULTI / SGF22 / F35 / AETR and start a new bind. Keep propeller removed or motors physically disconnected, throttle low, and treat the diagnostic as bench-only. The module's native USB port appears as a separate COM port. On Windows run `py -m pip install pyserial` once, then `py p51-v13/p51_v13_capture.py COM5 --dir p51-v13/logs`; stop with Ctrl+C. The utility sends no commands and writes timestamped `.raw` and checksum-checked `.lines` files. Record LED, beep and surface behavior alongside the log. `IDENT` encodes ID in its first numeric value (`0x080014` = 524308); `A0_LISTEN` uses 255 for no received frame; `ACK_EMPTY`, `A1_SEND`, `FLIGHT_START` and `OP_REPLY` show state progression. The optional confirmation probe emits `A1_REPLY` (length, first three bytes, last three bytes). Clock values are module microseconds modulo 2^32. The module USB logging path has no host command input.

**Recovery:** keep the known-good V13 or released F35 `.bin` on the SD card before testing. Stop the capture, power off the aircraft, use EdgeTX `Flash external module` to restore that known-good binary, then power-cycle radio and module. If EdgeTX does not recognize the diagnostic binary, do not force it; verify the 24-byte suffix and restore with the existing Multi module USB flashing procedure. Rebind the original aircraft if its stored receiver identity was changed. Neither the script nor logger flashes or transmits by itself.

## Interpretation

- `IDENT` differs from `0x080014` in the generated build: confirms the module's normal ID differs from stock; this alone does not prove a bind defect.
- Repeated `A0_LISTEN` with no `ACK_EMPTY`: the failure is before V13 confirmation. Wrong receiver acceptance, TX/RX configuration, timeout or RF hardware remain possible.
- `ACK_EMPTY` and A1, but no accepted aircraft state: identity alone did not solve it; A0 continuation, A1 receive policy and confirmation length remain hypotheses.
- `FLIGHT_START` and `OP_REPLY` without aircraft activation: link may exist but arming/control behavior differs. The P-51 report cannot establish its arming rule offline.

The archived V13 reference binary ends in `multi-x00000b81-01030477`; its production source and the captured stock link agree. The contributor's *actual flashed bytes* were not provided, so a wrong subtype/build or a mismatch between distributed and intended V13 cannot be ruled out from this repository alone.
