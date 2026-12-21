# A1 RF equivalence from preserved recorder words

## Sources and replay

Run `python3 -B a1_rf_compare.py > a1_rf_comparison.json` here. The script pins the Duet event index at `dc56677c30e2347521e3fee79bf53c3c4a317fd1` and original `.lines` fixtures at `63c8ff0a5a84cc9e3244033c80766387421e1546`. It verifies each source file's recorded SHA-256 before decoding every indexed A0, A1 and 50/51 frame. The resulting JSON gives each original filename, zero-based line, complete 256-bit recorder word, decoded fields, neighboring classified events and intervals. It also emits A0 and A1 generated cases for IDs `0800B1`, `080014`, and `41000F`, for all four initial PIDs.

The `@raw` line is a 256-bit recorder register word, not a continuous over-air IQ or bitstream capture. The packet's high bits preserve sampled address, PCF, payload and CRC. Low bits beyond the packet are shift-register residue and are not compared. The recorder supplies its own timestamp and channel. Our replay removes the XN297 scramble mask, independently extracts the PCF length, PID and NO_ACK, reverses payload bits, and recomputes CRC16/CCITT with initial `FFFF` and final `FFFF`. Its generation is a bit-equivalent extraction of V13 `XN297_WriteEnhancedPayload`, including address reversal into TX order, payload bit reversal, 10-bit PCF packing, scramble sequence and transmitted CRC. The nRF transport preamble and analog wave shape are not in the 256-bit word. V13's emulation sets a separate physical nRF TX address for that preamble.

## Results

| Stock source | Recoverable A0 | A1 | 50/51 | RF-level result |
|---|---:|---:|---:|---|
| F35 P051 | 384 | 4 | 2 | All CRC-valid, NO_ACK=0, V13-generated compared prefix equal at matching identity and PID. |
| F35 P052 | 65 | 0 | 1 | Same for visible A0 and 50. |
| P51 R1 | 1,350 | 2 | 0 | Same for visible A0/A1. |
| P51 R2 | 1,133 | 9 | 1 | Same for visible A0/A1/51 and empty ACK is separately documented. |
| F35 P050 | 0 | 0 | 0 | No qualifying bind frames in the indexed timeline. |

All 2,932 A0, 15 A1, and four 50/51 words have valid recomputed CRC and match V13 enhanced framing across the retained packet bits. All have NO_ACK=0. The A1 payload is `A1 00 00 00 00 08 00 B1` for F35 stock and `A1 00 00 00 00 08 00 14` for P51 stock. Address is `C7 95 3C BB A5`, channel 28, payload width eight. PID varies across successive A1 transmissions. Every observed stock A1 is exactly representable by V13's writer when supplied the same identity and PID. This is packet-format equivalence, not an assertion that the diagnostic module actually sent identical on-air packets at the same times.

The four confirmation payloads are F35 `50 00 00 08 00 B1` twice, F35 `51 00 00 08 00 B1` once, and P51 `51 00 00 08 00 14` once. They are six bytes, use the same address and channel, have NO_ACK=0, and pass CRC. Their PIDs are respectively 1, 1, 1 and 2. The F35 P051 `50` follows a visible A1 by 474 µs; an A1 follows it 31,347 µs later. Its `51` follows the preceding visible A1 by 32,308 µs. P51 R2 `51` follows the preceding visible A1 by 16,396 µs and precedes the next by 15,434 µs. An A1 in its own slot is missing from the recorder. These timing and identity-echo facts support receiver attribution. They do not provide a direction flag, so every individual 50/51 attribution remains an inference.

## V13 state path and limits

`SGF22_RF_init` configures enhanced scrambled 1 Mbps XN297 emulation, five-byte bind TX address and channel 28. `F35_send_bind` calls TX_EN then `XN297_WriteEnhancedPayload(packet,8,0)`. The writer's `static pid` increments modulo four on every enhanced write and is not reset by bind completion, address changes or radio mode changes. `XN297_SetTxRxMode(TX_EN)` flushes TX FIFO and writes PWR_UP; RX_EN flushes RX FIFO and writes PWR_UP|PRIM_RX. Mode transitions contain no active software 130 µs delay. The A0 TX-completion poll is followed by RX_EN and a 700 µs listen. A valid empty reply moves V13 to A1 after a 100 µs returned delay. Each A1 write then returns 15,910 µs; after the fourteenth send `F35_start_flight` calls BIND_DONE, changes TX and RX addresses to the identity-derived address, resets packet_count, and enters control. V13 has no A1 RX step and therefore does not consume 50/51 in the confirmation phase. The first operational packet uses a nine-byte payload. Because PID increments at the writer and is not reset, 14 A1 writes advance it by two modulo four. A receiver-side duplicate filter could depend on PID, but its internal state is unavailable.

Panchip's XN297L datasheet documents automatic ACK, ACK payload FIFO and timing fields; FAQ v1.4 §3.11 and SDK 1.0.6 enhanced RX example show a configurable response delay. The verified SDK example gives 647.5 µs from completed reception to ACK start, whereas 327.5 µs is a representable timing-field example that fits these captures. There is no aircraft register readback, silicon identification or receiver firmware, so none of these configurations can be assigned to either plane. See `RECONCILIATION.md` for register-level references and arithmetic.

## Duration and differential classification

P51 R2 has nine visible A1 packets spanning ten scheduled positions, with one unrecorded position near the 51. R1 has two visible A1s and a possible prefix gap. Thus ten is a defensible lower bound on *scheduled positions* for R2 under a continuous-slot model, while nine is the unconditional lower bound on actual captured transmissions. Fourteen is inherited from V13 and is not an observed P51 stock total. Long gaps before the first recorded operational packet leave no useful finite stock A1 upper bound without an assumed uninterrupted schedule and constrained handoff. `tools/p51_experiment/counts.txt` gives model-dependent feasible ranges. F35 P051 has four visible A1s and lost intervening frames; the visible 51 in a later phase slot does not set its total.

| Parameter | Classification | Reason |
|---|---|---|
| Captured A0/A1 bind address, channel, payload width, NO_ACK, enhanced PCF and CRC algorithm | Proven equivalent across stock F35, stock P51 and V13 generation at matching identity/PID | Every retained recorder packet prefix matches independently generated V13 bits. |
| A1 application payload | Equivalent only under matching identity | Identity bytes differ, other bytes agree. |
| Initial PID | Not observable for a diagnostic write without its RF line | Writer supports all four starting states. Stock samples show PID progression. |
| A1 phase start, post-ACK A0 tail | Proven different for V13 versus P51 stock | V13 begins A1 roughly 0.93–1.40 ms after A0; stock R2 has two extra A0 and grid-aligned A1. STOCK_HANDSHAKE changes this but failed with generated identity. |
| Stock total A1 count, receiver acceptance rule, duplicate cache and identity commit | Not observable | Captures lose frames and contain no receiver state. |
| 50/51 presence and handling | Proven different in observations, requirement unresolved | Stock F35 and P51 emitted visible 50/51; V13 never listens during A1. Successful F35 fresh binds establish tolerance for that omission in F35, not P51. CONFIRM_LISTEN logged no valid 50/51 with generated identity and 13 TX timeouts. |
| Operational address suffix and hops | Proven different by identity; derivations separately defined | CRC8 gives the address suffix. Identity-byte sum gives hop row and traversal selector. |

## Ranked remaining discrepancies

1. **Confirmation or identity commit at the receiver.** The stock A1 RF packet format is reproduced by V13, but the stock transmitter's entire confirmation duration and any response-dependent behavior remain unknown. F35 tolerates a 14-send burst without processing 50/51; P51 may not. Identity retention could be the consequence of this failure.
2. **Handoff timing and tail.** P51 stock sends two more A0s and uses the bind grid. The failed STOCK_HANDSHAKE generated-identity runs included that correction, so timing alone is insufficient, although the firmware provenance of the successful `080014` run conflicts across export fields.
3. **Operational acquisition after a valid bind.** Generated and stock identities select disjoint hop sets. The failed diagnostics contain no receiver-side channel or stored-identity observation, so zero operational replies cannot distinguish noncommit from missed acquisition.

No additional hardware work is justified by a packet-format discrepancy: all recoverable A1 stock words already match generated V13 RF framing at equivalent PID. The remaining missing observable is the P51 receiver's identity and RF channel state immediately after the last A1. A single discriminating future experiment would observe that state while a fresh nonstock identity is bound, with simultaneous A1 and 50/51 RF logging. No firmware or hardware was touched in this investigation.
