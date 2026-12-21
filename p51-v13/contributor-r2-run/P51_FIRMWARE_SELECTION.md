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
| A1 RF framing equivalence demonstrated | The recovered `recovered-independent-audit/A1_RF_EQUIVALENCE.md` replays original recorder words and the actual V13 C++ writer; both results reproduce offline. This establishes framing equivalence for visible stock frames, not identical diagnostic RF timing or receiver acceptance. | `63c8ff0`, `dc56677c`, recovered replay and checksums |
| Generated identities work on the F-35 | Correct (V13 design and bench) | hypothesis matrix (REC, CAL) |
| Historical A1 TX timeouts need care | **Explained.** The CONFIRM_LISTEN image powered down after each A1 listen, so every following A1 started from power-down. That is the R2 A0 mechanism (`R2_CAUSAL_INVESTIGATION.md` §1). Its "A1 #2–14 all timeout" says nothing about the P-51. R2's listening presets return to TX_EN after the window, so their A1s are warm | R2 source 980–1001; R2 report |
| The A0/timer findings do not explain the P-51 failure | Correct: every failing run reached ACK | R2 report §1 |

## 2. Ranked hypotheses and the experiment that separates them

| # | Hypothesis | Current evidence | Separating experiment |
|---|---|---|---|
| H-S | The receiver never commits a new identity; it keeps its stored 08 00 14 and ignores novel A1 identities. All "failures" are novel-identity runs; the only success is the stored identity | Fits everything recorded. Not contradicted | D-1 (stored state), D-2 (novel identity, same row) |
| H-R | Hop row or channel set matters (41000F's row-0 channels are unusable or unexpected by this receiver) | Fits everything recorded; confounded with H-S | D-2: 090013 has a **different address but the same row 3**, so the channels are identical to stock |
| H-C | A novel identity needs the stock confirmation (on-grid A1 + listening for 50/51) to commit | STOCK_HANDSHAKE with 41000F failed, but on row 0 (confounded with H-R) | D-3 (RX04), only if D-2 fails |
| H-D | Duration, packet count or cold A1 | No supporting evidence | RX02/RX09: **dropped** from the first pass. Run only if D-3 shows partial confirmation (50/51 without flight replies) |

**Rejected as non-discriminating for now:**
- RX00 (repeats the stock success; its only open question is H-S, which RX08 answers without binding);
- RX05/RX06 (already failed three times on hardware);
- RX03 (strictly less informative than RX04, which also listens).

## 3. Conditional procedure (bench only: prop off, aircraft restrained, throttle minimum)

Use `Run-P51-Step.ps1 -Step <id> -Rx <n> -Port COMx`. It records, checks the R2 hash, and prints the verdict. Keep every capture folder. After each step, write down the LED, surfaces and motor behaviour.

**D-1. Stored identity, no binding.** RX 8.
1. Start recording.
2. External RF on.
3. Power-cycle the aircraft.

| Result | Meaning | Next |
|---|---|---|
| `RECONNECT_REPLIES` (and surfaces respond) | Receiver holds 08 00 14 | D-2 |
| `RECONNECT_NO_REPLIES` | No operational reply was observed. Stored identity, control initialization, address/hop acquisition and capture coverage remain open. | Note it; still go to D-2 |

**D-2. Novel identity on the stock hop row.** RX 1 (exact V13 radio behaviour).
1. Start recording.
2. Put the aircraft in bind mode.
3. Press Bind on the Q X7.
4. Release after binding or after 30 s.

| Result | Meaning | Next |
|---|---|---|
| `BOUND_REPLIES` and surfaces work | At least one novel identity works. The earlier 41000F failure remains confounded by identity, address, hop row and confirmation history. | D-4 |
| `ACK_A1_NO_REPLIES` | No operational reply was observed on the stock hop row. Identity commitment, confirmation, address/hop acquisition and unseen control initialization remain open. | D-3 |
| `NO_ACK` | Acquisition differs from history (unexpected) | Stop, send captures |

**D-3. Novel identity with stock-like handover and confirmation listening.** RX 4, only if D-2 failed after ACK. Same actions as D-2.

| Result | Meaning |
|---|---|
| `BOUND_REPLIES` | The RX04 combination worked; its extra A0s, A1 grid and listening changes are not isolated. Stop and retain the capture. |
| A1 replies with code 50/51 and `echo_ok`, but no flight replies | Confirmation happens but commitment fails. Then RX09/RX02 |
| No 50/51 at all | No confirmation reply was captured. Receiver behavior remains unresolved because reply visibility and timing are limited. Stop and retain the capture. |
| `REPEAT_A1_TIMING_BROKEN` | A lost timer compare broke the A1 grid. Repeat D-3 once |

**D-4. Persistence, only after a D-2 or D-3 success.**
1. Power-cycle the aircraft.
2. Run RX 7 (novel identity, reconnect only): replies are expected.
3. Power-cycle again.
4. Run RX 8 (stock identity): **no** replies is compatible with replacement, but does not prove it without independent control and capture checks.

## 4. Known R2 anomalies and interpretation

- **A0 alternation** (about every second A0 times out). Normal for V13's A0 path. Not a fault; the analyzer ignores it.
- **Lost timer compare** (32,768 µs). In A0 polling it only delays an attempt, which is harmless. In D-3 (RX04, polled A1s) it would break the A1 grid. The analyzer reports `REPEAT_A1_TIMING_BROKEN`. D-1, D-2 and D-4 have no polled A1s.
- **Recorder labels.** The recorder's `integrity` field and its EPOCH "sequence gaps" can mislead. Read `p51_decide` output instead: it treats EPOCH discards as intentional and requires `unexplained_gaps = 0`.

## 5. Remaining requirements before distribution

1. **Done:** `p51_decide.py` checked on all R2 hardware captures; 152 lost revolutions detected in the bind capture; epoch discards accepted.
   **Not yet tested:** a capture containing ACK, A1, flight or A1_REPLY. Those code paths are unexercised by real data.
2. **Not yet tested:** the launcher on Windows. It only calls the existing recorder and the analyzer.
3. **Confirm with the contributor** that they still have the kit recovery image, and that the SHA-256 matches the kit `SHA256SUMS.txt`.
4. **Hardware validation of R2 with an aircraft:** none. The image is validated transmitter-only, with no aircraft. It is not a validated binding firmware.
