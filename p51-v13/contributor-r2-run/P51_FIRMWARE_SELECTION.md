# P51 contributor firmware selection (R2, evidence-based)

**Decision: no new firmware.** The hardware-tested R2 image already contains every experiment that can still discriminate between the open hypotheses. Each one is selected on the Q X7 by RX number:
- image: `consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin`
- SHA-256: `e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4`
- size: 63,060 bytes
- source: f8055a8
- artifact: 897aca5

One flash covers the whole decision tree. Building three to five separate binaries would add flashes and build risk without adding information. The contributor normally needs **2–4 runs**, each one bind attempt plus an aircraft power cycle.

**Recovery image (separate, known to control this P-51):** the kit image `P51_V13_STOCK_ID_AETR.bin`, SHA-256 `5c2772aa…2547`. Use the full hash from the kit's `SHA256SUMS.txt`. Its 22:25 run controlled the P-51 ("bound, motor and surfaces work"; `hopdiag-ng/docs/hardware/INVENTORY.md`, commit 66e4365). It is not in this repository, so the contributor uses their own copy. Their normal transmitter remains the ultimate recovery.

## 1. Evidence check (corrections in bold)

| Statement | Verdict | Primary source |
|---|---|---|
| Stock identity 08 00 14 controlled the P-51 | Correct: STOCK_ID run 22:25, 1 empty ACK, 14 A1, 2,002 flight replies | INVENTORY.md (66e4365) |
| Generated 41 00 0F got an empty ACK but no control | Correct, and **stronger than stated**: three images with 41000F failed after ACK. GENERATED (V13 timing); **STOCK_HANDSHAKE** (2 extra A0, A1 on the grid: 2 ACKs, 28 A1, 0 replies); CONFIRM_LISTEN (1 A1_REPLY 255/0/0, no 50/51). The stock-like handover alone does **not** rescue that identity | INVENTORY.md |
| The generated identity changed address and the whole hop set | Correct: 41000F gives row 0 (channels 12/27/42/57); 080014 gives row 3 (21/52/36/68); zero overlap | INVENTORY.md; R2 `SGF22_set_hops` (row = (high+low) mod 5) |
| Stock success may come from stored receiver identity | Correct and **unresolved**: 08 00 14 is the P-51's own stock-TX identity, so the receiver had it stored. The 22:25 "bind" may have been a reconnect | C1_P51_HANDOFF.md (63c8ff0); P51_CAUSAL_HYPOTHESIS_MATRIX.md H2 |
| Stock shows extra A0s, grid-aligned A1 and 50/51 responses | Correct as recorded (two more A0s after the first ACK; a six-byte 51 response at A1 index 6–7) | C1_P51_HANDOFF.md; hypothesis matrix "Fixed points" |
| The 14-A1 burst is not an established stock requirement | Correct: inherited from V13/F-35 | hypothesis matrix |
| A1 RF framing equivalence demonstrated | **Not verifiable here.** `A1_RF_EQUIVALENCE.md` is on no branch. The handoff's A1 payload `a100000000080014` matches the R2 builder for 080014 (`F35_build_bind_packet`) | 63c8ff0; R2 source |
| Generated identities work on the F-35 | Correct (V13 design and bench) | hypothesis matrix (REC, CAL) |
| Historical A1 TX timeouts need care | **Explained.** The CONFIRM_LISTEN image powered down after each A1 listen, so every following A1 started from power-down. That is the R2 A0 mechanism (`R2_CAUSAL_INVESTIGATION.md` §1). Its "A1 #2–14 all timeout" says nothing about the P-51. R2's listening presets return to TX_EN after the window, so their A1s are warm | R2 source 980–1001; R2 report |
| The A0/timer findings do not explain the P-51 failure | Correct: every failing run reached ACK | R2 report §1 |

## 2. Ranked hypotheses and the experiment that separates them

| # | Hypothesis | Current evidence | Separating experiment |
|---|---|---|---|
| H-S | The receiver never commits a new identity; it keeps its stored 08 00 14 and ignores novel A1 identities. All "failures" are novel-identity runs; the only success is the stored identity | Fits everything recorded. Not contradicted | D-2 (novel identity, same row). D-1 (RX08) can only **support** H-S if positive (stored identity accepted without a handshake); a negative D-1 is inconclusive (§3) |
| H-R | Hop row, channel set or another property of the 41000F identity (address, first byte) matters | Fits everything recorded; confounded with H-S | D-2 holds the channel set equal to stock with a different address. Success shows a novel identity can work; it does not prove the channel set was the only cause |
| H-I | Operation after confirmation needs control initialisation or operational-link setup that V13 does not reproduce (stock A1→flight is uncaptured, §5) | Not excluded by any record; the STOCK_ID success shows V13 operation works for a stored identity only | Not separable by R2. If D-2 and D-3 both fail after confirmation: capture the stock transition (§3, missing coverage) |
| H-C | A novel identity needs the stock confirmation (on-grid A1 + listening for 50/51) to commit | STOCK_HANDSHAKE with 41000F failed, but on row 0 (confounded with H-R) | D-3 (RX04), only if D-2 fails |
| H-D | Duration, packet count or cold A1 | No supporting evidence | RX02/RX09: **dropped** from the first pass. Run only if D-3 shows partial confirmation (50/51 without flight replies) |

**Rejected as non-discriminating for now:**
- RX00 (repeats the stock success; its only open question is H-S, which RX08 answers without binding);
- RX05/RX06 (already failed three times on hardware);
- RX03 (strictly less informative than RX04, which also listens).

## 3. Conditional procedure (bench only: prop off, aircraft restrained, throttle minimum)

Use `Run-P51-Step.ps1 -Step <id> -Rx <n> -Port COMx`. It records, checks the R2 hash, and prints the verdict with its **"cannot conclude"** notes. Keep every capture folder. After each step, write down the LED, surfaces and motor behaviour.

Two general caveats apply to every step:
- **Reply codes:** a 50/51 reply shows that the receiver answered an A1; it does not by itself prove identity commitment. No captured 50/51 does not prove rejection: the 700 µs single listen can miss replies.
- **Reconnect-only presets:** every stock power-on performs A0/ACK/A1 (§5). A receiver that requires that handshake fails reconnect-only presets (RX07/RX08) **even with the identity stored**.

**D-1. Reconnect-only with the stock identity.** RX 8.
1. Start recording.
2. External RF on.
3. Power-cycle the aircraft.

This step is optional: only a positive result is informative.

| Result | What it shows | Next |
|---|---|---|
| `RECONNECT_REPLIES` | The receiver holds 08 00 14 **and** accepts operation without a handshake | D-2 |
| `RECONNECT_NO_REPLIES` | Not interpretable: either the identity is not stored, or the receiver requires a handshake | D-2 |

**D-2. Novel identity on the stock hop row.** RX 1 (exact V13 radio behaviour).
1. Start recording.
2. Put the aircraft in bind mode.
3. Press Bind on the Q X7.
4. Release after binding or after 30 s.

| Result | What it shows | What it does NOT show | Next |
|---|---|---|---|
| `OPERATIONAL_REPLIES_AFTER_BIND` plus surfaces work | The receiver accepted at least one novel identity with V13 timing | That the 41000F failure was caused only by its channel set. 41000F also differs in address and first byte | D-4 |
| `NO_OPERATIONAL_REPLIES_AFTER_CONFIRMATION` | ACK and A1 were transmitted, but no operation followed | Which of identity commitment, operational-link/hopping setup (only the channel set equals stock) or control initialisation is responsible | D-3 |
| `NO_ACK` | Acquisition differs from history | — | Stop, send captures |

**D-3. Same novel identity with stock-like handover and confirmation listening.** RX 4. Run only if D-2 gave no operation after confirmation. Same actions as D-2.

| Result | What it shows | What it does NOT show |
|---|---|---|
| `OPERATIONAL_REPLIES_AFTER_BIND` | The bundle (2 extra A0, A1 on the A0 grid, listening, 28 A1) makes this identity work where V13 timing did not | Which element is necessary. Separating them needs RX03 (listen, no grid) and RX02 (28 A1, no listen) |
| 50/51 with echo, but no operation | The receiver answers A1 for this identity | Commitment. Control initialisation and operational setup remain open |
| No 50/51 and no operation | Nothing beyond D-2 | Rejection; replies can be missed |
| `REPEAT_A1_TIMING_BROKEN` | A lost timer compare broke the A1 grid | Anything. Repeat D-3 once |

**D-4. Persistence (after a D-2 or D-3 success).** Power-cycle the aircraft, then RX 7 (same novel identity, reconnect only).
- **Replies:** the novel identity was stored and operation without a handshake works.
- **No replies:** inconclusive, for the reconnect-only caveat above.
- **Optional:** a further power-cycle and RX 8. Replies there mean the stock identity is also still accepted, so the novel identity did not replace it.

**Missing coverage, not a new experiment.** No experiment here can observe the stock **A1→flight initialisation** (§5). If D-2 and D-3 both end in confirmation without operation, the next step is a stock-transmitter capture, not another firmware variant:
- see `P51_TRANSITION_STUDY.md` for the procedure and its blind intervals;
- a single receiver recording channel 28 and then channel 21 **cannot** capture the transition: the retune leaves a blind interval, and only one of four hop channels is visible;
- even simultaneous ch 28 + ch 21 receivers see only the packets on those two channels. Packets on 52/36/68, or on any other channel, stay unobserved, so the first operational packet is not guaranteed to be captured.

## 4. Known R2 anomalies and interpretation

- **A0 alternation** (about every second A0 times out). The same code path is in V13 source, so it is expected behaviour of this firmware, not a sign of a broken run. The analyzer therefore does not count it against a capture.
  - **Not established:** that it is harmless. A timed-out A0 is probably transmitted late (unverified, `R2_CAUSAL_INVESTIGATION.md` §4), and its effect on a receiver, including the P-51, has not been measured.
  - **Also not established:** that it caused the historical failures. Every historical run reached an ACK.
- **Lost timer compare** (32,768 µs). In A0 polling it delays one attempt by 32.8 ms; in the R2 bench capture that did not prevent further attempts. That is all the evidence shows.
  - **Effect on a receiver:** not measured.
  - **D-3 (RX04, polled A1s):** a lost compare would move an A1 off the grid. The analyzer reports `REPEAT_A1_TIMING_BROKEN`.
  - **D-1, D-2 and D-4:** have no polled A1s. A lost compare elsewhere (flight polls) has not been observed, and is detected only where the analyzer's interval checks apply.
- **Recorder labels.** The recorder's `integrity` field and its EPOCH "sequence gaps" can mislead. Read `p51_decide` output instead: it treats EPOCH discards as intentional and requires `unexplained_gaps = 0`.

## 5. Stock capture coverage of the A1→flight transition (commit 63c8ff0)

Sources: `hopdiag-ng/tests/fixtures/c1_hw_20261219/P51-R1-*` and `P51-R2-*`; `bind_state_table.csv` (research/duet-p51-forensics).

- **Only one instrument, one channel at a time.** The IRX4 hdng-rx firmware received with sync `710f55` on a single channel per acquisition. Bind captures were on **ch 28 only** (R1 A045, A047; R2 A048). Operational captures (ch 21/52/36/68) were **separate later acquisitions**.
- **R2 session (A048):** 917 A0, 9 A1, one empty ACK, one six-byte `51 00 00 08 00 14` about 2.3 ms after an A1 slot.
  - The capture **ends during the A1 phase**: the last frames are A1s at module time 1,351.979 s.
  - **1,170 bytes were lost** to USB drop, and 382 TX slots are missing.
  - The first operational frame (A050, ch 21) is at 1,433.06 s: **81 s later**.
- **R1 session:** A045 shows 1,180 A0 and no A1. A047 shows only 1 A0 and 2 A1.
- **Not captured:** the end of the stock A1 burst (stock A1 count unknown; ≥ 9), any packet between the last A1 and operation, the first operational packet, its counter, hop position and timing, and any initialisation or repeated packets on any channel.
  - The data cannot exclude special initialisation packets.
  - The first operational frame seen (A050) is **not** shown to be the first transmitted.
- **Fresh bind versus reconnect:** the stock sessions bound "the way you normally do", to an aircraft already holding 08 00 14. No fresh-identity stock bind exists. Every stock power-on shows the A0/ACK/A1 handshake.
- **R2 reproduction:**
  - Reproduced: A0 content, A1 content, bind address and channel, and the operational framing accepted by the P-51 (STOCK_ID run, V13 code).
  - Reproduced by RX04: 2 extra A0 and A1 on the grid.
  - **Unknown and therefore not reproducible:** stock initialisation between A1 and operation.
  - **Different:** R2's first operational packet uses V13's counter start (`packet_count = 0`, byte-0 bit 7 set); the operational slot is 3,970 µs (stock about 3,980 µs, uncalibrated); the reconnect-only presets skip the handshake that stock always performs.

## 6. Remaining requirements before distribution

1. **Done:** `p51_decide.py` passes `test_p51_decide.py`: 3 checks on R2 hardware captures and 6 on **synthetic** fixtures (real R2 firmware in the host harness with a modelled aircraft; ACK, A1, 51 echo, operation, reconnect, and a hand-made timer loss).
   **Not yet tested:** any ACK, A1, confirmation or operational record from real hardware.
2. **Not yet tested:** the launcher on Windows (no Windows host here). Its recorder arguments are checked against `bench_recorder.py`.
3. **Confirm with the contributor** that they still have the kit recovery image, and that the SHA-256 matches the kit `SHA256SUMS.txt`.
4. **Hardware validation of R2 with an aircraft:** none. The image is validated transmitter-only, with no aircraft. It is not a validated binding firmware.
