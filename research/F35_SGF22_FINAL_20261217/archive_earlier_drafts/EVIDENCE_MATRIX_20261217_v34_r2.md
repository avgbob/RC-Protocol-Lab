# SAYZON F35 receiver: evidence matrix, bench 2026-12-17 (HOPDIAG3.2 / 3.3 / 3.4), revision 2, 15:50

This replaces nothing; the earlier `results_campaign\EVIDENCE_MATRIX_20261217.md` and revision 1 (`EVIDENCE_MATRIX_20261217_v34.md`) are kept unchanged. Revision 2 adds the correction of the 64 ms interpretation (row 8a) and the id1-row deferral (row 20).

**Scope**
- Everything here describes receiver recovery behaviour only. None of it is a direct measurement of a factory
  transmitter's traversal.
- The receiver-to-transmitter correspondence is validated only on the two captured identities, 08 00 92 and 08 00 B1.
- Motors were physically disconnected throughout.

**Raw logs** (in the `lab\` folders)
- `hopdiag33\lab\bench-1217-v33\`
- `hopdiag34\lab\bench-1217-v34\raw_20261217_144341.log`

**Declarations:** `hdbridge\declarations\`, including the 3.4 EXP1-EXP4 files, the EXP4 amendment and the EXP4
corrigendum.

**Statistics**
- The unit is the round.
- Cycle tests use the zero-centred within-round Kendall statistic. Declared comparisons use a sign-flip over rounds.
  Holm correction is applied where several tests are declared together.
- "Preferred" means best of six cycles with selection-corrected p < 0.05. No identity is uniquely established.

**Identity labels:** from the B record (id0 id1 id2). Earlier tables labelled by id2 only, and no mix-up was found.

| # | Question | Experiment | Direct observation | Supported | Contradicted | Remaining ambiguity | Status / confidence | More hardware? |
|---|---|---|---|---|---|---|---|---|
| 1 | Payload content or change alters telemetry? | Mode P, 5 conditions | All within ~2.5 pp, none significant | No detectable effect | Payload responders (at this sensitivity) | Effects < 3-4 pp | Moderate | No |
| 2 | Why did sticks raise replies (Dec 15)? | Handling test | Radio lifted 94-97 % vs flat 85 %; sticks add nothing | Radio geometry | Stick effect | - | High | No |
| 3 | Replies off the anchor? | Mode X, rows 3 and 0 | None | Replies only on the addressed anchor | Off-anchor telemetry | - | High | No |
| 4 | What does a new identity need? | bindid with INIT AUTO | Power cycle + fresh bind + throttle step; ACK alone insufficient | As stated | "A0 ACK = accepted" | Throttle vs any valid control event | High | No |
| 5 | Does a one-channel cut interrupt? | Retain-one | Short dropout even with the stock order | Receiver steps along a fixed cycle | Literal "no interruption" | - | High | No |
| 6 | Does recovery follow the transmitted order? | ASC/DESC/TABLE on many identities, incl. 09 00 91 (3.4) | Same cycle in every order | Fixed internal recovery order | Follows TX traversal | - | High | No |
| 7 | Channel quality / schedule as alternatives? | Held-out prediction | Cycle model best | Single cycle per identity | Quality, scan, schedule | - | High | No |
| 8 | Does the receiver advance in silence, and how fast? | 3.4 EXP4 on 08 00 92: frozen gaps 16-128 ms (72), advancing 47.6 / 79.4 ms (6), probes N 1/3/8/11 (12) | Steps rise monotonically with silence (1 step at 52-104 ms, 2 at 84-151, 3 at 128-176, 4 at 172-219); declared prediction round(D/31.76) right in 34/72; probe arrival ~70 ms (39->71) and ~45 ms (71->39 via 24), independent of probe density | Receiver-clock-driven advance (timeout scanning or hybrid), descriptively | Opportunity-limited advance (descriptively); strict one step per 31.76 ms fits poorly | Timeout constants, path dependence; frozen vs advancing TX state (n 6) | **Frozen-gap trials INVALID for the declared timing test (C1): all 72 have a TX-complete timeout on the first post-gap packet (16b). C1 not evaluated. Reported descriptively only.** Advancing and probe blocks valid but small | Only after the radio wake-up fix |
| 8a | **Correction: 64 ms blackouts (3.3, 97, 15 trials)** | Re-audit of the 3.3 raw log | The 64 ms gaps were frozen gaps (state GAP). All 15 have the same TX-complete timeout on the first post-gap packet; GAP was not a counted state, so the trials were marked valid | - | - | - | **Earlier interpretation withdrawn.** "Free-running cycle, one step per tour" (moderate, exploratory) is not supported: the trials carry an uncounted TX timeout, and EXP4 shows the step rate is not one per 31.76 ms (2 steps at 64 ms is consistent with EXP4's descriptive data, not with a per-tour clock as such). Reclassified as descriptive, timing-contaminated | - |
| 9 | Per row or per identity? | Same-row pairs | Different cycles in the same row | Identity-dependent | Row-fixed, global | - | High | No |
| 10 | Sum parity predicts direction (declared)? | PARITY_4ID | B1 L, 8E H, 92 H, 97 UNRESOLVED | - | Parity as declared; quotient-plus-parity (retired) | - | As declared | - |
| 11 | Which selector maps identity to cycle? | OWN (declared); **EXP1 09 00 91** (declared primary, 12 rounds, 3 orders); **EXP2 08 05 92** | 09 00 91: sum beats XOR 10:1 (Holm p 0.007) and id2 10:1 (Holm p 0.008); best of 6 = asc (corrected p 0.0007). 08 05 92: id1-included cycle 24-71-39-55 beats ascending 9:0 rounds (p 0.004) | **v = (id0 + id1 + id2) & 3** | id2 & 3; (id0 ^ id2) & 3; id1 excluded | 3 of 12 transitions in 09 00 91 mismatch (all onto 24, +1 tour) | **Preferred (declared), high-moderate** | No |
| 12 | Does the mapping predict a new identity? | 93 prospective | 10/12, 0 mismatches | Mapping 0 table / 1 desc / 2 asc / 3 table-reversed | - | - | Moderate-high | - |
| 13 | Rows 1-3 | Screening + **EXP3 targeted** | 94, 95, 90, 96 preferred. **8F**: rule closer in 10/10 targeted cuts (p 0.002), only 61->15 tested, mean error 1.9 tours. **08 00 91**: rule 5, alt 2, ties 3 (p 0.28) | 8F rule cycle partly | - | 8F reverse direction untested; 91 not separated | **8F partially supported; 91 unresolved.** No further matrices planned for either | Optional |
| 14 | Receiver order = factory TX order? | Stock captures TX1, TX2 | Match on 2 identities | Correspondence on 2 | - | All others untested | Moderate | Yes (more captures) |
| 15 | Stock-like vs uniform timing | LIVE blocks | No detectable effect | - | - | Underpowered | Low-moderate | Optional |
| 16a | Scheduler integrity | Per-slot SEND audit | 3.4: 0 anomalies in measured windows; lead-in glitch of 3.2/3.3 eliminated (0 in all 3.4 trials) | Timing-valid | - | ~600 us late SEND at session-end scoring (not in trials) | High | No |
| 16b | Frozen-gap RF execution | EXP4 audit | First packet after every frozen gap is a TX-complete timeout (72/72; 3.3 64 ms gaps 15/15). Gap length exact (+-1 us), sequence frozen, no scheduler deviation | Radio power-down during the gap; crystal restart > 600 us TX timeout | Classification defect (TXTO is correct) | - | **Confirmed defect blocking frozen-gap tests** | Fix: pre-wake to standby ~2 ms before gap end |
| 17 | Control acceptance per channel | - | Video servo-tag cancelled | - | - | Needs direct servo-output measurement | Unresolved | Yes |
| 18 | Weak channels ("lowest-channel effect") | 78 209 locked kept windows, 3.3 + 3.4 | Same channel, same rate across identities and rows: 15-21 at 0.45-0.59, 49 at 0.42-0.50, 52 at 0.65-0.78, 12 at 0.68-0.77, 24 at 0.80-0.84, others 0.77-0.87. 71 flat at 0.81-0.86 across all 8 slot positions (probe N = 1) | Physical frequency | Frequency rank; spacing; slot position for strong channels | 15/18/21 only ever in slots 0/1 (slot position and sequence state not excluded for them); transmitter vs receiver vs environment not separable | Exploratory, moderate | Optional 3-min probe test on 21 |
| 19 | ±1-tour recovery residuals | Per-transition residuals | Onto 24: -1 (97), +1 (09 00 91, 08 05 92); onto 45, 33, 49, 52: +1 | - | "Lowest channel is special" (24 is good, and signs differ) | Partly missed opportunities on weak channels | Open | - |
| 20 | Row rule with id1 | 08 02 92 preregistered row 4 vs row 1 (`HOPDIAG34_ID1_ROW_DEFERRAL_20261217_1545.json`) | Not run | - | - | 3.4 sets the address from id0 id1 id2 but always hops on (id0+id2)%5, so only row 4 can be transmitted; a row-4 failure could not establish row 1 | **Deferred** until an explicit hop-row override exists | Yes (firmware override, then 1 power cycle) |

## Current mapping (receiver recovery order)

- **Row:** `(id0 + id2) % 5`. This is the module rule, verified by replies on the expected row. Whether id1 enters
  the row rule is untested.
- **Selector:** `v = (id0 + id1 + id2) & 3`, applied to the row's channels in ascending order:
  - 0 → 1-3-2-4
  - 1 → 1-4-3-2
  - 2 → 1-2-3-4
  - 3 → 1-4-2-3
- **Evidence:**
  - found post hoc on 10 identities;
  - validated prospectively on OWN, 93, 09 00 91 (declared primary) and 08 05 92 (declared);
  - consistent with both stock captures.

## Minimum remaining tests

1. **Row rule with id1** — needs a host-settable hop-row override for the custom identity (address unchanged), then
   08 02 92 with both candidate rows in one bound session. Deferred; preregistration on file.
2. **Frozen-gap timing** (only if the receiver timeout constants matter) — needs the radio pre-wake fix; then one
   declared block with randomised anchors and an opportunity-preserving permutation null.
   Items 1 and 2 can share one firmware update (3.4.1).
3. Optional: weak-channel separation (probe N = 1 keeping 21 on 08 00 91, ~3 min, no firmware). Not today.
4. Control acceptance: direct servo-output instrumentation (future).
5. Factory traversal: further stock transmitter captures are the only direct test.

Not planned: further 8F or 91 matrices; repeats of completed experiments for significance.
