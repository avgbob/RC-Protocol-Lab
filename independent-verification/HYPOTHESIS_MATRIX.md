# P51 binding and initialisation: hypothesis matrix (independent)

This builds on the existing work:
- `p51-v13/contributor-r2-run/P51_FIRMWARE_SELECTION.md` (H-S, H-R, H-I, H-C, H-D);
- `P51_TRANSITION_STUDY.md`;
- `SGF22_INIT_EVIDENCE.md`;
- `hopdiag-usb-audit` (timer and wake findings).

Protocol discovery is not restarted.

## State vocabulary

| State | Meaning |
|---|---|
| **TX** | Transmitted by the module (logged) |
| **OBS** | Observed by an RF instrument |
| **RX** | Received by the aircraft. Only inferable |
| **DEC** | Decoded by our tools |
| **ACK** | An empty ACK to A0 |
| **CONF** | A 50/51 response to A1 |
| **OP** | Flight replies after A1 |
| **CTRL** | Surfaces or motor respond |

"Bound" is used only for CTRL.

**Fixed facts (all cited in the documents above):**
- Stock identity 08 00 14 reached CTRL with V13 timing (STOCK_ID run: 2,002 replies).
- Generated identity 41 00 0F reached ACK, but not OP or CTRL, in three variants.
- RX01 (09 00 13) has the **same identity sum (28) as 08 00 14**: the same hop row (28 mod 5 = 3) and the same order (28 & 3 = 0). Only the address and CRC differ. This verified arithmetic makes RX01 the clean separation of address from channel set.

| ID | Exact claim | Supporting | Contradicting | Unresolved assumptions | Predicted observation | Alternatives | Existing evidence that could resolve | Minimum new experiment |
|---|---|---|---|---|---|---|---|---|
| H-S | The receiver keeps its stored identity (08 00 14) and never commits a novel one | Only success uses the stored identity. All novel-identity runs reach ACK only | None | ACK is given to any identity (ACK ≠ commitment) | RX01: ACK, no OP | H-R, H-I | None (no novel-identity success exists anywhere) | **E-1** (RX01 bind) |
| H-R | Address or row-specific property of 41 00 0F breaks it (row 0 channels 12/27/42/57) | 41000F changes row and address together | None | Channel 12 or 27 lies in an interference band at the bench (INF) | RX01 reaches OP | H-S | Instrument noise floor on ch 12/27 in existing captures (not yet checked) | E-1 |
| H-I | Operation needs stock post-A1 initialisation (counter start, first hop, start delay) that V13 lacks | Transition never captured | V13 counter-0 start works with the stored identity | A reconnecting receiver tolerates any start, a committing one may not | RX01 fails while RX08 (reconnect) succeeds | H-S | None: no capture covers the A1→operation interval (study §2) | E-2 (transition capture), after E-1 |
| H-C | A novel identity needs the stock confirmation (on-grid A1 + listening) | Stock shows 2 extra A0 and grid A1 | STOCK_HANDSHAKE 41000F failed, but on row 0 (confounded with H-R) | 50/51 seen once (255/0/0) | RX04 reaches CONF and OP where RX01 does not | H-S | — | E-1b (RX04), only if E-1 fails |
| H-D | Duration, count or cold A1 matter | None | — | — | Only RX02/RX09 succeed | — | — | Not recommended until E-1 and E-1b |
| H-T | The TIMER2 lost compare (32.768 ms gap) causes bind failure | Defect present in V13/R2 (CMP, EMU) | Every failing run reached ACK; events need a precise lateness (IV-F008); stored-identity run succeeded with the same scheduler | Receiver tolerance of one 32.8 ms gap during A1 | Failures correlate with logged wrap signatures in A0/A1 intervals | Random | **Existing R2 and V13 logs: compute the wrap signature per run** (tool exists: `p51ctl_host.py` `wrap_events`). Offline, not yet done for the P-51 runs | **Resolved offline (E0_RESULTS.md): rejected for all six runs.** No wrap in any A1/A0 interval or in 2,001 OP intervals |
| H-W | The R2 A0 alternation (radio power-down start-up) affects bind | HOPDIAG frozen-gap TX timeouts 72/72 (HW-HIST); 3.4.1 wake fix 21/21 | Failing runs reached ACK, so A0 delivery is adequate | — | No effect on post-ACK outcome | — | Existing ACK logs | None (de-prioritised) |
| H-A | The stock A1 count depends on power-on order (2 vs ≥ 9 seen) | R1 A047: 2 A1 (aircraft first); R2 A048: ≥ 9 | Capture loss can drop A1s | Instrument reception completeness on ch 28 | Order-dependent A1 count with rpd > 0 | Capture loss | Re-decode A047 for missing slots on the A0 grid (offline) | Part of E-2 |
| H-K | Stock starts operation mid-sequence (counter ≠ 0) | FAMILY: upstream SGF22 0x26 | V13 counter-0 works with the stored identity | The family analogy transfers | First operational byte-0 tour value ≠ 0x80 | — | None (no transition capture) | E-2 |

**Offline actions with the highest value:**
1. ~~H-T against existing logs~~: done, rejected (E0_RESULTS.md). The same analysis also shows identical A0 alternation in success and failure (H-W non-discriminating) and a 525 ms FLIGHT_START→first-reply time.
2. Check H-R's ch 12/27 noise in existing instrument captures.
3. Check the H-A A047 slot completeness.
