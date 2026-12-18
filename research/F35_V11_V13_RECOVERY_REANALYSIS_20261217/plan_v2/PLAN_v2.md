# Confirmation plan, revision 2: V11 vs V13 recovery (pre-registered before any run)

**Status:**
- Revision 2, 17 Dec 2026, with the corrections asked for on approval at 22:42. It revises revision 1 (`plan/PLAN.md`, kept unchanged) along the ten review points.
- **Approved in principle on 17 Dec, 22:42.** Approval covers **Stages 1 and 2 only**, run under every operator checkpoint. **Stage 3 is not authorised.** It needs separate approval after Stage 2's results have been reported.
- **Corrections in this version:**
  - Stage 1 handles the aircraft's throttle-activation requirement, including after a power cycle.
  - Stage 1 verifies the baseline RX number and the generated identities (S1.0) instead of assuming 2F 00 3D.
  - The Stage 2 likelihood handles late and censored recoveries.
  - P3 latency is capped.
  - Skipped-session handling is consistent between the reconstruction script and the pre-registration.
  - Simulated power is stated as conditional on the simulation's models and assumptions.
  - The campaign ends by restoring the normal firmware.
- **No new firmware.** Stage 1 uses the existing production `F35_V13_AETR.bin`. Stages 2 and 3 use the existing `HOPDIAG341_USB.bin`.
- **Left unchanged:** production firmware, every release, PR #1231, V11, V12 and V13.
- **Safety:** motors physically disconnected and every existing interlock preserved (`OPERATOR_REQUIREMENTS_v2.md`).
- **Runs:** nothing is queued or flashed except at an operator checkpoint, after the operator says "go".

## 1. What changed from revision 1

| # | Review point | Revision 2 |
|---|---|---|
| 1 | Experiment A was retain-one, not single-channel loss | **Verified in source: HOPDIAG 3.4.1 cannot suppress only the anchor.**<br>- The suppression masks are: all but one kept rank; all; none; all but the anchor; one neighbour (`HOPDIAG341_CAPABILITY_CHECK_v2.md` §1).<br>- This is documented as a limitation. The anchor-loss latencies (V13 67.5 vs V11 51.6 ms, selectors 1–3) are labelled *model-derived* everywhere.<br>- Retain-one is renamed "three suppressed, one kept" and never called realistic interference. It moves to optional Stage 3 |
| 2 | Prioritise B | Full blackouts are now **Stage 2, the first diagnostic** |
| 3 | Receiver-clock discriminator | Built into Stage 2.<br>- Gaps 8 / 40 / 96 / 164 ms, chosen where the 40–42 ms model and the 31.76 ms model (plus two hybrids) predict different first-reply slots: 29 / 24 / 20 of 32 cells.<br>- **T0** (initial loss timeout) and **D** (scan dwell) are estimated separately by profile likelihood |
| 4 | Genuine identical-traversal negative control | Arm **N**: an ASC session identical in RF to arm A, labels randomised within each block. The firmware and request file cannot tell A from N |
| 5 | Statistics | - Unit = session (the firmware changes order and gap only between sessions).<br>- Power by simulation of the exact schedule, with chained anchors, the firmware's per-round permutation and per-session heterogeneity.<br>- Anchor balance reported from the logs.<br>- Exact within-block label permutation; CI by test inversion; no trial-level resampling.<br>- Per-selector only (selector 2); no pooled claim.<br>- Non-significant = INCONCLUSIVE unless TOST shows equivalence.<br>- Censored / failed recoveries kept and counted, with a stop rule.<br>- An INCONCLUSIVE row in every decision table |
| 6 | B allocation and firmware support | - Exact allocation: 8 sessions, 16 blackouts and 16 controls per arm, 2 sessions per gap per arm.<br>- `schedule_stage2.csv` and the draft request file contain exactly that.<br>- Support verified in source: gap via SR, traversal via C_ORDER (both idle-only), minimum rounds 2, mandatory no-cut control, ACQ at each session start |
| 7 | Full wall-clock budget | Every step, from the measured 17 Dec timings: **≈ 22 min bench** (4 of it flashing), plus 3 min scoring. Over 15 min, justified in `OPERATOR_REQUIREMENTS_v2.md`; a lean variant (≈ 19 min) is offered |
| 8 | Shorter C | **Stage 1:** 5 checks, about 5 min plus the flash.<br>- Kept: bind, telemetry, surfaces, the three orders V11 never sent, reconnect after aircraft and radio power loss.<br>- Removed: the 5-minute subjective comparisons and the V11 runs |
| 9 | No built-in V11 preference | Rewritten (§6): factory fidelity and recovery are separate objectives; neither version is called superior without evidence for that objective |
| 10 | Staged campaign | Stage 1 smoke → Stage 2 blackout + clock + negative control → Stage 3 retain-one only if Stage 2 leaves the mechanism uncertain |

## 2. Campaign (order as run)

| Step | Purpose | Firmware | Time | Runs when |
|---|---|---|---|---|
| Flash 1 + **S1.0** | Measure the baseline RX number n0 and the identity generated at n0 … n0+4 (HOPDIAG H record; same identity generator as V13) | `HOPDIAG341_USB.bin` | 2½ + 4 min | Checkpoint 1 |
| **Stage 2** | Blackouts by traversal + receiver-clock discriminator + negative control (PREREG_S2). **Results reported before anything else** | `HOPDIAG341_USB.bin` | 12½ min + 3 min scoring | Checkpoints 2–3 |
| Flash 2 + **Stage 1** | Production V13 functional smoke (PREREG_S1), at the RX numbers measured in S1.0, with the activation blip after every bind and power cycle | `F35_V13_AETR.bin` | 7½ min | Checkpoint 4 |
| Flash 3 + **restore** | Normal firmware (named by you at checkpoint 5), RX number back to n0, bind and surface check | the normal firmware | 3½ min | Checkpoint 5 |
| Stage 3 | Interleaved retain-one (PREREG_S3) | — | — | **Not authorised.** Separate approval only, after Stage 2 |

**Why Stage 2 now runs before Stage 1:**
- It uses the same three flashes (r6 → HOPDIAG → V13 → normal).
- HOPDIAG must be on the module to measure the identities that Stage 1 relies on.
- Stage 1 and Stage 2 are independent (different firmware), so neither needs the other's result first.

**Bench total:** about 30 min (6 of it flashing), plus 3 min scoring.

**Not testable with existing firmware:** single-channel (anchor-only) interference. A direct measurement would need a firmware change, which this campaign does not make.

**In parallel:** Grok's reconstruction of the stock transmitter timing continues independently. It is a likely better route to the recovery mechanism than a larger retain-one campaign, which is one more reason Stage 3 stays optional and unauthorised.

## 3. What each stage resolves

| Open question | Resolved by | Can existing data settle it? |
|---|---|---|
| Does the production V13 binary work (bind, telemetry, control, new orders, reconnect)? | Stage 1 | No. It has never been bench-run |
| Is the receiver clock 40–42 ms (M40) or 31.76 ms, and what are T0 and D separately? | Stage 2 P1 | Partly. The E2 frozen-gap trials (TABLE only) favour M40 (14/18 vs 1/18, log-LR 27.7), but they were in the fit and leave T0 40–52 / D 32–44 ms |
| Does the model hold under the V13 traversal after a blackout? | Stage 2 P2 | No. E2 was TABLE only |
| After a full blackout, does V13 recover faster or slower than V11 (selector 2)? | Stage 2 P3 (estimate; expected INCONCLUSIVE) | No |
| Does the pipeline produce false differences? | Stage 2 NC | No |
| After a single-channel loss, is V13 slower? | **Not resolvable here.** Stages 2 and 3 can only strengthen or weaken the model behind the prediction | No |

## 4. Statistical design (summary; details in PREREG_S2 §4)

- **Randomisation unit:** the session. Order and gap are fixed per session by the firmware.
- **Blocks:** 8 blocks of (T, A, N) at one gap, in random order, seed `0xB2C0DE`.
- **Chaining:** trials within a session are chained (the receiver's anchor after a blackout is wherever it caught up), so trials are never treated as independent.
- **Order contrasts:**
  - statistic = mean over blocks of the session-mean difference;
  - exact permutation of the two compared labels within each block (256 relabelings; smallest two-sided p 0.0078);
  - 90 % / 95 % CI by test inversion;
  - **EQUIVALENT** only if the 90 % CI is inside ±7.94 ms (one dwell);
  - otherwise **INCONCLUSIVE** unless p < 0.05.
- **Anchor-standardised sensitivity:** reported with its number of usable cells.
- **Anchor balance:** counts per label × anchor (× gap) from the logs, against the predicted 3.4–5.1 per label × anchor.
- **Clock model:** likelihood ratio, threshold ln 20, over four models. T0 and D are estimated separately (profile, 95 % region).
- **Per selector vs pooled:** Stage 2 confirms selector 2 only.
  - The existing four-identity retain-one data stay exploratory and are not pooled with Stage 2.
  - No pooled V11/V13 statement is made from this campaign.
- **Failed recovery:** censored at the end of the measurement block (about 4 s), kept and counted. Two or more censored trials in an arm make the order contrast `INCONCLUSIVE_CENSORED`.
- **Skipped sessions:** not re-run. Fewer than 6 complete blocks makes the contrast `INCONCLUSIVE_BLOCKS_LOST`.
- **Negative-control gate:** a `DIFFERENT` negative control voids P3.

**Operating characteristics** (simulated, PREREG_S2 §5). These figures are **conditional on the simulation's assumptions**: the four clock models, the reply-mixture rates taken from 17 Dec, the per-session heterogeneity and the chaining model. They are **not a guarantee of power on hardware**.
- **Clock model:** in simulation, the right one of the four models is chosen in every run when the truth is one of them.
  - When the truth lies between the models (for example T0 36 / D 44 ms), the four-way decision still says "M40". In that case only the separate (T0, D) estimates show the difference, and P1 is reported as the nearest of the four models, not as proof of M40.
- **T0 / D:** 95 % regions are about 7.5 / 8 ms wide.
- **P3 blackout order effect:** **not powered for equivalence** (about 6 %; expected INCONCLUSIVE about 88 %). About 21–24 blocks would be needed for 80 %.
- **Negative control:** false-positive rate 3 %.

## 5. Predicted results

| Stage | Prediction |
|---|---|
| S1.0 | n0 and the identities are measured, not predicted. The earlier records give 2F 00 3D for the module's own identity on 17 Dec, with the last byte +1 per RX number; that is the expectation S1.0 tests |
| 1 | All five checks PASS, with the activation blip after every bind and after the power cycle. Normalised disassembly shows V13 differs from V11 only in `SGF22_init()` (the hop-order set-up) and the vector table, and host identity validation is ALL PASS. Stage 1 checks that the new orders work on the real aircraft |
| 2 P1 | **M40.** T0 region about 7.5 ms wide around 41.7 ms; D region about 8 ms wide around 39.7 ms |
| 2 P2 | **M40** under the V13 traversal |
| 2 P3 | V13 traversal about 2–4 ms **faster** after these blackouts (model). Most likely outcome **INCONCLUSIVE** |
| 2 NC | Not DIFFERENT |
| 3 | Not authorised. Its trigger would not fire if P1 = P2 = M40. If ever run: V13 about 13 ms slower to the step-1 channel (DIFFERENT with 63 % power) |

Per-cell predictions: `predictions_stage2.csv`. Simulation outputs: `sim_*.txt`.

## 6. Production decision rules (neutral)

**Two separate engineering objectives:**
- **O1, factory fidelity:** transmit the traversal the factory transmitter sends.
  - Current evidence: V13 matches the factory traversal for the captured identities and the receiver recovery orders (identity validation). V11 does not for selectors 1–3.
  - This campaign adds only functional evidence (Stage 1).
- **O2, recovery performance**, per interference type:
  - **O2a, full blackout:** measured by Stage 2 P3 (selector 2, bench).
  - **O2b, single-channel loss:** **not measurable with the existing firmware**. Model-derived only: V13 slower by about 16 ms mean for selectors 1–3, identical for selector 0.
  - O2b's credibility rises or falls with Stage 2 P1/P2 (and Stage 3 if run). It does not become a measurement.

**Rules:**
1. Neither V11 nor V13 is declared superior overall. A statement of superiority is made only per objective, and only where that objective has evidence of the right kind (measured, not model-derived) for the scenario claimed.
2. A version can be proposed for production only if it has passed a functional bench check. For V13 that is Stage 1. A Stage 1 FAIL blocks V13 as built and says nothing about V11.
3. No outcome of Stages 1–3 by itself justifies changing production firmware, any release or PR #1231. Any change must name the objective it serves (O1 or O2a/O2b) and cite measured evidence for it.
   - For O2b that evidence does not exist and cannot be produced here.
   - In-flight loss statistics (whether blackouts or single-channel losses dominate) are also unknown, and they decide how O2a and O2b should be weighed.
4. Choosing between O1 and O2 is a maintainer decision, not something this campaign settles. These outcomes are expected to bear on it:

| Outcome | Bearing on O1 (fidelity) | Bearing on O2 (recovery) |
|---|---|---|
| Stage 1 PASS | V13 is functionally usable as the fidelity candidate | none |
| Stage 1 FAIL | V13 as built is not usable | none |
| Stage 1 INCONCLUSIVE | Repeat the unclear check; no claim | none |
| P1 / P2 = M40 | none | O2b prediction (V13 slower after anchor loss) keeps a confirmed mechanism; still model-derived |
| P1 or P2 = NOT_M40 | none | O2b prediction withdrawn until re-derived |
| P1 or P2 INCONCLUSIVE | none | O2b unchanged (exploratory); Stage 3 becomes eligible for a separate approval decision (never automatic) |
| P3 DIFFERENT (either sign) | none | O2a measured for selector 2 |
| P3 EQUIVALENT | none | O2a: no difference beyond 1 dwell for selector 2 |
| P3 INCONCLUSIVE (expected) | none | O2a: no claim |

## 7. Files (revision 2)

All files are new; revision 1 files are untouched.

| File | Content |
|---|---|
| `PLAN_v2.md` | This plan |
| `HOPDIAG341_CAPABILITY_CHECK_v2.md` | Firmware facts with source lines; the anchor-only limitation; measured timings |
| `PREREG_S1_production_V13_smoke_v2.md` | Stage 1 |
| `PREREG_S2_blackout_clock_negctrl_v2.md` | Stage 2: design, analysis, predictions, decision table |
| `PREREG_S3_retain_one_optional_v2.md` | Stage 3 (optional, with trigger) |
| `OPERATOR_REQUIREMENTS_v2.md` | Exact operator steps, checkpoints (1–5, including the firmware restore), wall-clock budget |
| `schedule_stage2.csv` | Deterministic schedule (seed 0xB2C0DE): 24 sessions with label, gap, order, rounds |
| `DRAFT_NOT_QUEUED_S2_blackout_clock_v2_0_prelude.json`, `DRAFT_NOT_QUEUED_S2_blackout_clock_v2_1_main.json` | Bridge requests (pre-registered content; queued only at their checkpoints) |
| `predictions_stage2.csv`, `make_predictions_v2.py` | Per-cell predictions under four clock models |
| `f35b_model.py`, `f35b_schedule.py`, `f35b_analysis.py`, `f35b_trials.py`, `f35b_report.py` | Model, schedule, pre-registered analysis, log + bridge result → trial table and session status (time-based mapping), report |
| `f35b_sim.py`, `f35s3_sim.py`, `sim_*.txt` | Operating characteristics of Stages 2 and 3, including degraded catch rates, late or censored replies and clocks between the four models (all conditional on the simulation's assumptions) |
| `check_existing_E2.py`, `check_existing_E2_output.json` | The same analysis on the existing E2 frozen-gap trials |
| `dryrun_simulated_trials.csv`, `dryrun_simulated_report.json` | End-to-end dry run of the report on simulated data |
| `SHA256SUMS_v2.txt` | Checksums |
