# P51 causal hypothesis matrix

**Question:** what does the SAYZON P-51 require before it accepts a new transmitter identity? This is separate from making one hard-coded identity work.

**Evidence used**

| Source | Location | What it contributes |
|---|---|---|
| Stock P-51 and F-35 bind recordings | `research/duet-p51-forensics-20261220`: `P51_DIAGNOSTIC_FORENSIC_REPORT.md`, `P51_CLOSING_ADDENDUM.md` | Stock behaviour (REC) |
| Historical CONFIRM_LISTEN diagnostic run | As reported in `DeepSeek_P51_Radio_State_Audit(1).zip` → `CONFIRMATION_TARGETED_AUDIT.md` on `main` | The raw export is not in the repository and was not re-verified here (DS) |
| F-35 bench calibration | `research/F35_TIMING_CALIBRATION_20261217/REPORT.md` | Includes the K=1 standby result (CAL) |
| Pinned diagnostic and V13 source | — | SOURCE |
| Independent model | `tests/` | MODEL |

No probabilities are assigned. "Smallest discriminating experiment" refers to the bench plan (`MINIMAL_BENCH_VALIDATION_PLAN.md`) and its preset numbers.

## Fixed points (agreed by all sources)

- The stock P-51 transmitter identity is 08 00 14, address `550800148f`.
- On air, the stock P-51 uses channels 21, 52, 36, 68. V13's rule predicts exactly these for 08 00 14: row 3, order 0 (REC).
- Every diagnostic preset except RX05/RX06 uses the same row and order. RX00 and RX08 use the stock identity itself (`verify_stage1.py` output).
- Stock P-51 bind (REC, one visible hand-over):
  - A0 every ~15.915 ms; empty ACK ~480 µs after the slot.
  - Two more A0s after the first logged ACK, then A1 on the A0 grid.
  - 51 echo at A1 index 6–7; A1 continues after it.
- V13 (SOURCE):
  - A1 #1 100 µs after the ACK listen, 0.93–1.40 ms off the A0 grid.
  - 14 A1s; no listening during A1.
  - A1 #2–14 launched from powered PTX standby.
  - Binds the F-35, including novel identities (REC, CAL).
- The only P-51 diagnostic run with content (DS), from the CONFIRM_LISTEN image with a generated identity:
  - ACK_EMPTY received.
  - A1 #1: listen result length 255 (invalid decode).
  - A1 #2–14: all A1_TX_TIMEOUT.
- INFERENCE: **the P-51 acknowledged an A0 carrying a novel identity.** If identity filtering exists, it acts after acquisition.

## Matrix

### H1. Novel identity rejection

- **Supporting evidence**
  - No novel-identity P-51 bind has ever been recorded succeeding.
  - All three stock identities seen start with 0x08.
- **Contradicting evidence**
  - The P-51 ACKed an A0 carrying a generated identity (DS).
  - The F-35 accepts novel identities with the same V13 code (REC).
- **Unresolved**
  - Whether rejection happens at A1 or at flight entry.
  - Whether the 0x08 first byte matters.
  - No run has isolated identity with V13 radio behaviour held exactly.
- **Smallest discriminating experiment:** **RX00 vs RX01**, both exact V13 after `80a675f`.
  - Only identity bytes 1 and 3 differ. Row and order are the same.
  - Fresh aircraft power cycle for each.
  - Outcome: OP_REPLY count plus surface response.

### H2. Stored identity and reconnect behaviour

- **Supporting evidence**
  - SAYZON receivers keep a bound identity: K=1 aircraft reconnected without a rebind about a minute later (CAL, operator observation, not measured).
  - The P-51 has been bound to its stock 08 00 14 transmitter (REC).
- **Contradicting evidence**
  - None.
- **Unresolved**
  - Whether a failed V13 attempt overwrote the stored identity.
  - Whether a novel bind persists across a power cycle.
- **Smallest discriminating experiment:** **RX08** (stock identity, no bind) after an aircraft power cycle.
  - Writes nothing to aircraft storage, so run it first.
  - Replies ⇒ storage still holds 08 00 14 and V13's operational link is valid for the P-51.
  - Then **RX07** (novel identity, no bind): replies are expected only if a novel bind was ever stored.

### H3. Incorrect hop membership or traversal

- **Supporting evidence**
  - None for the P-51.
- **Contradicting evidence**
  - Channels, order, payload and neutral bytes of the stock P-51 all match V13 for 08 00 14 (REC).
  - The 0.25 % period difference is within the uncalibrated clock.
- **Unresolved**
  - Traversal order has been checked for row 3 / order 0 only. RX05/RX06 (row 0) are the only other row in the matrix.
  - Selectors 1–3 are untested on the P-51.
- **Smallest discriminating experiment:** **RX08.** Operational replies at the stock identity show that membership and order are right for row 3 / order 0. No new preset is needed.

### H4. Insufficient A1 confirmation count

- **Supporting evidence**
  - Stock keeps sending A1 after the 51.
  - The F-35 stock 51 came at A1-phase slot 15–18 (REC).
- **Contradicting evidence**
  - The P-51 stock 51 came at A1 index 6–7, well inside 14 (REC).
  - V13 binds the F-35 with 14.
- **Unresolved**
  - The P-51 sample is one bind, with 1,170 USB bytes lost in that capture.
- **Smallest discriminating experiment:** **RX01 vs RX02** (14 vs 28 A1, both exact V13 after `80a675f`).
  - Only if RX01 fails and H2 and H6 have been checked.

### H5. Incorrect post-ACK timing

V13 puts A1 #1 100 µs after the listen with no extra A0s; stock puts it on the A0 grid after two more A0s.

- **Supporting evidence**
  - This is the earliest source-versus-stock divergence (REC).
- **Contradicting evidence**
  - The F-35 binds with V13 timing.
  - Only one P-51 hand-over has been observed.
- **Unresolved**
  - Whether the P-51 is still in its ACK state 100 µs later.
  - RX04 changes two things at once: two extra A0s **and** the grid position. They cannot be separated, and both are stock behaviour.
- **Smallest discriminating experiment:** **RX03 vs RX04**, both listening, so 50/51 also becomes visible.
  - Valid only after the inter-A1 power-state fix (finding C2). At `80a675f` RX03/RX04 power down between A1s and RX01/RX02 do not.

### H6. Confirmation-stage radio power state

- **Supporting evidence**
  - **K=1** (CAL): PTX standby between slots, CE active, on this module and the F-35, gave 0 acknowledgements from the first slot. The loss persisted after the run. V13's A1 #2–14 are the only V13 transmissions made from that state (SOURCE).
  - The historical CONFIRM_LISTEN run (DS): A1 #1 (cold) completed; A1 #2–14 never showed TX_DS. That is a radio-state failure in the confirmation phase. MODEL: no power-down after the A1 listen/timeout, plus "no TX after PRX→PTX with CE active", reproduces 1 completed and 13 timeouts exactly.
- **Contradicting evidence**
  - V13 binds the F-35 with exactly the warm A1 state.
  - K=1's first slot was cold and also failed, so K=1 is not fully explained by the transmit state (CAL).
  - The pinned diagnostic and V13 never perform a PRX→PTX switch without a power-down (SOURCE, MODEL).
  - A cold A1 is the same physical start as every A0, which completes; so power-down **timing** is not the issue (CAL, MODEL).
- **Unresolved**
  - Whether warm A1s radiate correctly: TX_DS from standby has never been read.
  - What K=1 did to the aircraft.
  - The historical image's source is missing.
- **Smallest discriminating experiment**
  - Transmitter-only first (bench plan T3/T4): passive TX_DS read for warm A1s, plus the SPI transcript; and the PRX→PTX test.
  - Then, only if RX00 fails: **RX00 vs RX09** (proposed: identical to RX00 but powering down after each A1).

### H7. Diagnostic-induced timing interference

- **Supporting evidence**
  - The historical image flushed USB inside RF callbacks (`DIAGNOSTIC_AUDIT.md`).
  - `p51_record` runs inside callbacks before radio operations, with a µs-scale cost that has not been bounded on hardware.
  - Service time and USB interrupt jitter are unmeasured.
- **Contradicting evidence**
  - At `76d1f7c` there is no USB or formatting inside callbacks (SOURCE, `verify_stage3`).
  - No service call starts with 1,500 µs or less to go, so any call under 1,500 µs cannot delay a callback (MODEL: 0 lateness).
  - The 100 µs ACK-to-A1 step is never served, because the gap is under 900 µs.
- **Unresolved**
  - The real maximum service time.
  - Interrupt jitter on SPI.
  - Record cost.
- **Smallest discriminating experiment:** transmitter-only, no aircraft (bench plan T1/T2).
  - Lateness and service-time counters plus SPI timing, with option 0 vs option 1 on the same preset.
  - Acceptance criteria L-1 to L-3.

### H8. Recorder failure concealing valid operational replies

- **Supporting evidence**
  - At `76d1f7c` every capture opened after module start-up is labelled DATA LOSS.
  - RX07/RX08 cannot record IDENT, RECONNECT or FLIGHT_START under the instructed procedure.
  - A disconnect splices stale bytes.
  - `complete_capture` can hide an unsent tail.
  - All MODEL-verified (`LOGGER_TIMING_AND_INTEGRITY_AUDIT.md` L1, L4, L7).
- **Contradicting evidence**
  - OP_REPLY lines that do arrive are still counted in `operational_reply_lengths` even when `data_loss` is set.
  - The mislabelling hides the **classification**, not the replies.
  - Loss in the middle of a capture always leaves a sequence gap.
- **Unresolved**
  - Whether any past run was misclassified.
  - Re-parse the raw `usb.raw` files directly (they are kept byte-exact) and ignore the stage text.
- **Smallest discriminating experiment:**
  - Re-parse the existing raw captures. No hardware needed.
  - Fix L1/L4 before any new aircraft run.
  - Keep `usb.raw`.

## What would establish "accepts a new identity"

All three of these, for a novel identity, with the stored-identity state known beforehand from RX08:

1. OP_REPLY on the novel identity after a bind (RX01).
2. Surfaces respond to the novel identity.
3. After an aircraft power cycle with no rebind, RX07 (same novel identity, reconnect only) gets replies **and** RX08 (stock identity) does not.

One plain fact sets the order of the experiments: nothing yet shows that V13's radio behaviour, unchanged, fails with the **stock** identity on the P-51. RX08, then RX00, answer that before any identity or timing variable is touched.

## Bearing on the diagnostic design

- H6 is the only hypothesis with a measured effect on this aircraft family, through K=1, that the current matrix cannot test.
  - At `76d1f7c` every A1 preset was cold, so there was no warm control.
  - At `80a675f` the baselines are warm and the listening presets cold, so power state is confounded with listening.
- Hence the two matrix changes in finding C2, and a single extra preset (RX09) that is flashed with the others and run only if RX00 fails.
