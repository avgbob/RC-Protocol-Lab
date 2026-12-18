# Pre-registration S1 (revision 2, corrected): functional smoke test of the production V13 binary

**Status:** committed as a pre-registration before any run. It replaces PREREG_C.

**What was removed from PREREG_C:**
- the four 5-minute subjective stick comparisons;
- the V11 runs;
- tests 2, 3 and 7.

**Binary:** `F35_V13_AETR.bin` from `f35bridge\F35_V13\` (SHA-256 `3276faf4…ab34`).
- It is checked against `SHA256SUMS.txt` before flashing.
- No other build, no modification.

**What this stage establishes:**
- The production V13 binary binds, carries telemetry, drives every control surface once the aircraft is activated, holds the link on the three hop orders V11 never sent, and reconnects after a power interruption without a rebind.
- It is functional evidence on the bench only. It says nothing about flight, interference or recovery latency.

## Corrections in this version

1. **Throttle activation.** The aircraft's control surfaces become active only after a small throttle input. This is needed after every bind **and again after every aircraft power cycle**.
   - Every check below includes the activation blip: raise the radio throttle slightly, then return it to minimum. Motors stay physically disconnected.
   - Surfaces are judged only after the blip.
   - Surfaces that do not respond **before** the blip are expected behaviour, not a FAIL.
2. **Identity verified, not assumed.** The baseline RX number and the identity each RX number generates are **measured in step S1.0** before any order is tested. The rows below are defined by the **V13 selector** they exercise, and the RX numbers are filled in from S1.0. Nothing assumes the baseline identity is 2F 00 3D.

## S1.0 Identity verification (runs on HOPDIAG 3.4.1, before Stage 2; no aircraft needed)

**Why HOPDIAG can measure the production identity:**
- HOPDIAG and V13 share the identity generator `F35_initialize_identity()`, which builds id0 / 00 / id2 from the module ID and the radio's RX number.
- The only V13 change is the hop step that follows it (`V13_SOURCE_DIFF_vs_V11.patch`).
- HOPDIAG logs the generated identity in its **H record** (`own0`, `own2`) every 30 s.

**Procedure:**
1. The operator reads the RX number of the normal F35 model on the Q X7. This is **n0, as measured**.
2. With HOPDIAG running and logged, the operator sets RX number n0, waits 40 s, and says so.
3. Claude reads the newest H record after the change.
4. Repeat for n0+1 … n0+4, as far as needed to find RX numbers for V13 selectors 1, 2 and 3.
5. If an H record does not change after an RX-number change, the operator power-cycles the radio and waits 40 s more.
6. Finally the operator sets the RX number back to n0.

**For each RX number Claude records:** identity id0 00 id2, sum = (id0 + id2) & 0xFF, row = sum % 5, selector = sum & 3, the V13 order, and the V11 order.

**Selection rule (fixed now):** for each selector s ∈ {1 (DESC), 2 (ASC), 3 (REV)}, use the smallest RX number ≥ n0 whose measured identity has selector s.
- If no RX number in n0 … n0+7 gives a selector, that row is NOT RUN and reported as such.
- The identity at n0 is reported. If it is not 2F 00 3D, every earlier document that assumed 2F 00 3D for n0 gets a correction note.

**Result of S1.0:**
- **VERIFIED:** an H record is read for each RX number used.
- **NOT VERIFIED:** no H record change can be obtained. Then Stage 1 does not run, because the orders under test would be unknown.

## Checks (production V13)

**Bind procedure (as used on this aircraft):**
1. Radio on, at the RX number under test.
2. Plug in the aircraft battery. Selecting a new identity needs this aircraft power cycle.
3. Press Bind on the radio.
4. When binding ends, give the activation blip.

| # | RX number (from S1.0) | V13 order exercised | Steps | PASS | FAIL | INCONCLUSIVE |
|---|---|---|---|---|---|---|
| S1.1 | n(sel 1) | DESC | Bind as above. Read telemetry A1/A2. Move each stick through its full range and back. CH5 through 3 positions. About 30 s | Binds within 30 s; after the blip every surface follows its stick in the correct direction; A1/A2 shown; no interruption seen | No bind within 60 s (2 attempts), or a surface wrong or dead **after** the activation blip, or no telemetry while bound, or a visible interruption | The operator cannot tell (for example telemetry screen not shown); repeat once |
| S1.2 | n(sel 2) | ASC | As S1.1, about 20 s of movement | As S1.1 | As S1.1 | As S1.1 |
| S1.3 | n(sel 3) | REV | As S1.1, about 20 s | As S1.1 | As S1.1 | As S1.1 |
| S1.4a | Stay on n(sel 3) | REV | Unplug the aircraft battery for 5 s, plug it back in, do **not** bind. Give the activation blip (required after a power cycle). Move the sticks | Control and telemetry resume **without a rebind**, after the blip; record the seconds to telemetry and to control | Needs a rebind, or does not resume within 30 s after the blip | Unclear whether a rebind happened |
| S1.4b | Stay on n(sel 3), aircraft stays powered | REV | Switch the radio off for 5 s, then on; do not bind. Record whether the surfaces respond without a blip; if they don't, give the blip | Control and telemetry resume without a rebind; record the seconds and whether a blip was needed | Needs a rebind, or does not resume within 30 s | Unclear |

**What S1.4b records:** whether activation is needed after a radio-only interruption. It is an observation with no prediction. Either answer is a PASS, as long as no rebind is needed.

**Out of scope:**
- The middle-byte and overflow identities cannot be produced by V13 from an RX number. They were measured with HOPDIAG (C1, C2, D, F).
- The TABLE-order RX numbers, where V11 = V13, are not tested; one can be added as a regression baseline (+1¼ min).

**Record:** a new sheet, `V13_SMOKE_OBSERVATIONS_v2.csv` (the existing template is not overwritten).
- Columns: check, RX number, identity (measured in S1.0), selector, time, bind seconds, blip given, A1/A2 shown, surfaces OK after blip, interruptions, reconnect seconds, blip needed after reconnect, result, notes.

**Stage result:**
- **PASS:** all five checks pass.
- **FAIL:** any check fails. Stop and report. V13 is not fit as built; V11 is unaffected.
- **INCONCLUSIVE:** a check is still unclear after one repeat.
- **NOT RUN:** S1.0 found no RX number for a selector.

**Safety:**
- Motors physically disconnected throughout.
- The activation blip is the only throttle input, small, and returned to minimum at once.
- No interlock is bypassed.
