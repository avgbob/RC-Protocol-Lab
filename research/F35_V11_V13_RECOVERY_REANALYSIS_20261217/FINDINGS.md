# V11 vs V13 recovery: re-analysis of the original slot-level bench data (17 Dec 2026)

**Scope.** This is an analysis of existing data only:
- the raw HOPDIAG 3.2–3.4.1 USB logs (every per-tour `W` record);
- the 3.4.1 E2 blackout table;
- the Dec 14 and Dec 17 calibration data;
- the bench PC's V13 folder;
- Grok's audit at `ad909980` on branch `research/v11-v13-rf-performance-audit-20261217`.

No firmware was built, nothing was flashed and no experiment was queued. Production firmware, V11, V12, V13, releases and PR #1231 are unchanged.

**Labels used throughout:**

| Label | Meaning |
|---|---|
| **[Measured]** | Counted directly from raw records |
| **[Derived]** | Computed from measured data with a stated model |
| **[Untested]** | Not checked by any experiment |
| **[Descriptive]** | Observed during sessions that were not designed to compare V11 and V13. These observations are not controlled experimental measurements |

**Terms:**
- **V11 order:** the SGF22 table order.
- **V13 order:** the identity-derived factory order. It is also the stock transmitters' order and the receiver's recovery cycle.
- **Retain-one cut:** for about 2 s the transmitter suppresses three of its four channels and keeps sending only one (the kept channel).
- **RX step j:** the kept channel is j positions after the anchor in the receiver's cycle.
- **TX position p:** the kept channel is p dwells after the anchor in the transmitted order.
- **Matched (V13):** p = j for every step.

## Decision

| # | Question | Answer |
|---|---|---|
| 1 | What additional evidence was extracted? | **Slot timelines rebuilt from the raw logs (new).**<br>• 600 retain-one cuts (519 comparable).<br>• Every kept-channel opportunity is timed from the last anchor packet. Earlier exports gave only trial summaries.<br><br>**Other new extractions:**<br>• 313 spontaneous migrations in normal four-channel transmission.<br>• Anchor reply-gap histograms over all logs.<br>• An E2 re-timing from the last transmitted anchor packet.<br><br>**Found on the bench PC, never committed:** the V13 bench-observation sheet. It is a blank template (section 7). |
| 2 | Is V13's retain-one recovery disadvantage reproducible? | **Yes.**<br>• **[Measured]** All four direct identities are slower under V13. Pooled, step-balanced: +24.5 ms (mean-based, Grok 24.8) and +16.9 ms (median-based).<br>• **[Measured]** It is reproduced cell by cell by a two-constant receiver timing model: 404/519 trials are caught at exactly the predicted slot. That equals the 0.81 reply probability of a receiver that is present. |
| 3 | Does it survive correction for diagnostic scheduling bias? | **Yes.**<br>• **[Measured]** The cut always starts at TX index 0, so latency timed from the cut start mixes in the anchor's position in the tour (4–28 ms).<br>• Re-timed from the last transmitted anchor packet, the pooled difference is +25.1 ms (mean-based) or +16.9 ms (median-based), 4/4 identities.<br>• **The effect is not a cut-phase artifact.** It is locked to the last anchor packet. |
| 4 | Is it visible during normal uninterrupted operation? | **In steady-state reply statistics: no.**<br>• **[Measured]** Anchor reply gaps and outage frequencies do not differ consistently between orders, and the receiver listens on one channel in steady state.<br><br>**In spontaneous anchor migrations during normal four-channel transmission: yes [Descriptive].**<br>• Under V13 order, recovery on the next cycle channel took a median of 67.5 ms (n 38).<br>• Under other orders it took 47.6 ms (n 184); one-sided permutation p 0.0003.<br>• Both medians are exactly the model's predictions. |
| 5 | What can be concluded about control-link performance? | **[Derived]** In steady state the receiver hears the same two packets per 31.76 ms on its anchor under either order, so the control rate is identical.<br><br>**Channel-selective loss** (the anchor channel lost, the others still heard):<br>• **[Derived]** V13 holds the receiver off for 67.5 ms after the last anchor packet. V11 averages 51.6 ms on identities whose order differs (selectors 1–3), and is identical on selector 0.<br>• That is about 16 ms, or four control packets, longer per event.<br>• The receiver can only receive on the channel it listens to, so the first reply marks the first control packet received.<br>• **[Untested]** Whether any servo output is affected.<br><br>**Broadband blackouts [Derived]:** the model predicts no meaningful difference. Mean recovery after the blackout ends is 18.3 ms (V13) against 17.2–21.4 ms (V11); worst case 35.7 ms (V13) against 51.6 ms (V11).<br><br>**The stock transmitters behave as V13 does,** because they use the same order. |
| 6 | Can the remaining question be resolved from existing data? | **The bench questions, yes:** the mechanism, reproducibility, the scheduling bias, steady state, and anchor-only versus blackout behaviour.<br><br>**Not from bench data:**<br>• How often channel-selective losses (as opposed to broadband ones) occur in flight.<br>• Whether a ~16 ms longer gap is perceptible.<br>Both need flight logging or servo-output measurement. |
| 7 | Shortest decisive bench experiment? | **None is needed for the V11/V13 decision.** The only untested model prediction is that blackouts recover equally under V13 order (E2 used the table order only). An optional check using the existing HOPDIAG 3.4.1 binary is in `OPTIONAL_CONFIRMATION_EXPERIMENT.md`. Nothing has been queued. |

## 1. What the retain-one experiment actually measures

### 1.1 Implementation trace [Measured, source and raw records]

**State machine:**
- **Trial sequence:** mode S, comp 1 (HOPDIAG 3.3 and 3.4, `F35_hopdiag_core.h`). Each trial is `SETTLE` (256 slots, all four channels) then `MEAS`.
- **MEAS start:** `SETTLE → MEAS` happens only at `pos == 7`, so MEAS always starts at tour position 0, the slot of TX index 0.
- **Cut window:** `[sr_phase, sr_phase + cutlen)` measured slots, with `sr_phase = 0` in every retain-one session (3.4 `D` records: phase 0 in all trials). So the cut always begins at TX index 0, whatever the anchor's position in the tour.
- **Kept channel:** in 3.3 it is chosen by absolute frequency rank (`cond − 1`), not relative to the anchor.
- **Chaining:** trials follow one another without re-acquisition, so each trial's anchor is wherever the previous cut left the receiver.

**Which order runs:**
- Every trial in a session transmits the session's single order; orders were run as sequential sessions.
- `cpid`, the control PID, keeps advancing through suppressed slots.
- No resume or retry logic depends on order. Retain-one trials are never repeated (`R_OK` always).

**Timing integrity:**
- 0 scheduler anomaly (`O`) records fall between 64 slots before any comparable cut and its first reply.
- 0 bad checksums in the 3.3 and 3.4 logs.

**What it measures:**
- **Intended:** how fast the receiver finds a kept channel under each transmitted order.
- **Actual:** the latency from the cut start to the first reply on the kept channel. The cut start sits 4.0, 11.9, 19.8 or 27.8 ms after the last anchor packet, depending on where the anchor is in the TX tour (anchor TX index 3, 2, 1 or 0).
- **Consequence:** the anchor-index mix differs between sessions (table in `output/summary.txt` §2). Cut-referenced latencies therefore carry a nuisance offset.
- **Measured from the last anchor packet instead,** the latencies line up into sharp, order-independent receiver steps (§2).

### 1.2 Grok's four identities, reproduced [Measured]

The step counts are identical to Grok's for every identity and arm.

| Identity | V13 order | Step-balanced V13 − V11 (cut start, mean) | Same, from the last anchor packet (mean) | From the last anchor packet (median) |
|---|---|---|---|---|
| 08 00 B1 | DESC | +43.1 | +43.9 | +16.5 |
| 08 00 8E | ASC | +32.3 | +33.9 | +16.5 |
| 08 00 92 | ASC | +10.8 | +10.8 | +13.2 |
| 09 00 91 | ASC | +11.7 | +11.7 | +21.2 |
| **Pooled** | | **+24.5** (Grok +24.8) | **+25.1** | **+16.9** |

The B1 mean is dominated by one 929 ms trial: session 7, trial 2, step 3, 58 opportunities missed. The model does not explain it (§2.3).

## 2. The receiver's recovery timing (new)

### 2.1 Step boundaries are locked to the last anchor packet [Measured]

The table counts, at each kept-channel opportunity before the first catch, how many trials caught it (from `output/catch_by_slot.csv`). Slots are counted after the last transmitted anchor packet.

| RX step | Never caught at or before | First caught | Typical catch rate once present |
|---|---|---|---|
| 1 | slot 9 (0/50) | slot 10: 4/50; slot 11: 38/45 | ~0.8 |
| 2 | slot 19 (0/102) | slot 20: 4/102; slot 21: 40/53 | ~0.8 |
| 3 | slot 29 (0/52) | slot 30: 2/52; slot 33: 47/59 | ~0.8 |

- **Step timing [Measured]:** the receiver reaches cycle step j about 10·j slots (39.7·j ms) after the last anchor packet. Packets launched exactly at slot 10·j are caught 4–8 % of the time, so the step boundary falls a fraction of a millisecond after that launch.
- **Reply gaps are mostly not lost packets [Measured]:** in 60 trials the last anchor dwell got no reply at all. Their step boundaries still line up with the last *transmitted* anchor packet: step 1 slot 11: 9/9; step 2 slot 21: 7/8; step 3 slots 33/35: 12/13.
- **[Derived]** Most missing replies are therefore the aircraft choosing not to reply while it is still receiving, not lost packets. Missing telemetry is not missing control.
- **Last reply as the time origin:** timing from the last *reply* instead blurs every edge (`output/summary.txt` §3).

### 2.2 Two-constant model [Derived, fitted on retain-one, tested on independent data]

**The model:** after the last received packet the receiver stays on its channel until T0. It then listens on cycle step 1 during [T0, T0+D), step 2 during [T0+D, T0+2D), and so on, round its four-channel cycle (step 4 is the old channel again). It catches the first packet sent on the channel it is on.

**Fit:**
- **Fitted values:** T0 = 40–43.5 ms and D = 38–43 ms (plateau); D = 10 slots = 39.7 ms is used.
- **Retain-one:** 404/519 trials are caught at exactly the predicted opportunity, and 443/519 within the first two. 0.78 matches the 0.81 pre-cut reply probability of a receiver that is present.
- **E2 (independent: blackouts, table order, not fitted):** 19/27 exactly, 21/27 within two. Timing is from the last transmitted anchor packet before the blackout.
- **Consistency with earlier analysis:** this agrees with the 3.4.1 note that the receiver "advances on its own clock, roughly one step per 40–50 ms". It replaces the "about one tour per step" wording in the final findings and Grok's "~24–32 ms timeout".

**Observed against predicted, per cell** (slots after the last anchor packet):

| RX step | TX position 1 | TX position 2 | TX position 3 |
|---|---|---|---|
| 1 | **17 (model 17), V13** | 11 (11) | 13 (13) |
| 2 | 25 (25) | **27 (27), V13** | 21 (21) |
| 3 | 33 (33) | 35 (35) | **37 (37), V13** |

**Why the matched order is slowest at every step [Derived]:**
- Under V13 the step-j channel is sent at slots 2j−1 and 2j after the anchor, repeating every 8 slots.
- The receiver arrives at about 10j = 2j + 8j, the instant right after one of those visits.
- So under V13 the receiver always arrives just after a visit and waits a full tour, at every step.
- The other positions put a visit 1–5 slots after the receiver arrives.

**This is not a cut-start artifact.** It depends only on the last anchor packet and on the receiver's 10-slot step.

### 2.3 Not explained by the model [Measured]

- **Late catches:** 115/519 first catches come later than the first predicted opportunity. 39 of them are at the second predicted opportunity, which fits one missed reply (443/519 within two). The remaining 76 include longer stays on a step: catches beyond the 10-slot window, for example step 2 at slots 33–36 and step 3 at slots 41–49.
- **One 929 ms outlier:** B1 DESC, 58 missed opportunities.
- **[Untested]** Whether the receiver's step length varies, or it occasionally restarts its timer, cannot be decided from these data.

## 3. Normal operation

### 3.1 Spontaneous migrations [Descriptive]

**What was counted:** 313 anchor migrations in tours where all four channels were sent normally, outside any cut or probe (`derived/natural_migrations.csv`). 222 went to the next cycle channel (step 1) within 60 slots.

| Group | n | Median delay, last old-anchor reply → first reply on the new channel |
|---|---|---|
| V13 order (matched) | 38 | 17 slots = 67.5 ms |
| Other orders | 184 | 12 slots = 47.6 ms |

- **Significance:** one-sided permutation p 0.0003.
- **Agreement with the model:** by TX position the medians are 17 / 11 / 13 slots, exactly the model's 17 / 11 / 13.
- **Where they occurred:** most events are in mode 9 sessions (280 of 313), including the resume periods after cuts. Uninterrupted LIVE mode had 27 migrations in ~138,000 anchor replies, about 2 per 10,000 replies.
- **Not controlled:** these events are pooled across sessions and are not a designed comparison.

### 3.2 Steady state [Measured]

Anchor reply-gap frequencies on the four direct identities show no order effect beyond session drift. Gaps of 9 slots or more occur at 3.4–6.3 % in both arms, with mixed signs (`output/steady_state_gaps.csv`). This agrees with Grok.

### 3.3 Aircraft reply state across outages [Measured]

- **Empty/status alternation:** it continued across the outage in 402/519 trials.
- **Reply PID:** it stepped by +1 (mod 4) in 360/519 trials. The PID is 2-bit, so +1 is indistinguishable from +5, +9 and so on.
- **First reply after recovery:** it came on the first packet of the kept dwell in 457/519 trials.
- **[Derived]** The aircraft's reply state pauses during the outage. That is consistent with it receiving nothing while it is on a channel that is not being transmitted.

## 4. Timing and frequency confounders (calibration package and logs) [Measured]

- **SPI RF_CH cost (8 µs) and launch timing:** these are microseconds against the 3.97 ms slot quantization of the receiver steps. They cannot move a catch by a slot.
- **Scheduler anomalies:** 0 near any comparable cut.
- **Instrumentation:** HOPDIAG's slot period is the production 3,970 µs. The step boundary is set by the receiver's own timer.
- **Weak frequencies (channels 15–21, 49):** the step boundaries are measured across all five rows and line up the same way. Weak channels change how often a reply is caught (final findings; Grok), which the model treats as reply probability. [Untested] whether they also move step timing.
- **Activation and binding history:** all comparable cuts came from bound, telemetry-active sessions. Chained anchors change the step mix, which is why every comparison is step-balanced or per cell.

## 5. Implications and hypotheses (exploratory; no production change recommended)

**Recovery depends on transmitter–receiver cycle alignment [Derived].** The receiver steps every ~1.25 tours (10 slots), the transmitter repeats every tour (8 slots). Over the six cyclic orders relative to the receiver cycle (`output/summary.txt` §7):

| Order | Anchor-only loss, mean recovery | Blackout recovery, worst case |
|---|---|---|
| Factory order (V13) | 67.5 ms (worst of the six) | 35.7 ms (best of the six) |
| The other five orders | 51.6 ms | 51.6 ms |

**What else follows:**
- **Recovery and steady-state reception use different mechanisms [Derived].** Steady state is single-channel listening, two packets per tour, with about 19 % of replies withheld at rest. Recovery is a free-running timer scan.
- **A different transmit schedule could theoretically shorten channel-selective recovery without changing the frequency set** (any non-factory order; [Untested] on hardware for anything except the measured cells). It would give up the factory order's bounded blackout worst case.
- **Other SGF22-family implementations:** if their receivers share this 10-slot step, a transmitter that matches the factory traversal inherits the same channel-selective behaviour. [Untested] Only F35 receivers were measured.
- **Release-note expectation contradicted [Derived]:** the V13 release notes expected matching the traversal to "align the transmitter with where the receiver looks during recovery". For single-channel recovery the data show the opposite: the matched order sends the receiver's next channel just before the receiver gets there.

## 6. Reconciliation with Grok's audit (`ad909980`)

**Confirmed:**
- Steps and counts per identity and arm.
- The pooled +24.8 ms (+24.5 here).
- The (RX step, TX position) cell pattern; matched is slower at steps 1–3.
- Steady state has no order effect.
- Selector 3 (REV) was never transmitted.
- E2 used the table order only.

**Corrected:**
- **Timeout scale:** the receiver's first step is ~40–44 ms after the last anchor packet, and later steps follow every ~39.7 ms. It is not a "~24–32 ms timeout".
- **The mechanism:** the matched visit lands right before each step boundary. It is not a visit "at ~15.9 ms before the receiver has timed out".
- **"Deterministic cut-start phase" as the cause:** the cut start does shift cut-referenced latencies by 4–28 ms. The disadvantage, however, is locked to the last anchor packet and appears in spontaneous migrations too.
- **"Random-phase real-world fades average it out":** that is true for broadband blackouts (model: equal means). It is not true for channel-selective loss, whose phase is fixed by the last received anchor packet.

**Limitations of the audit:**
- Mean-based statistics are dominated by one 929 ms trial.
- With four identities the exact sign-flip p cannot go below 0.125.
- All latencies are timed from the cut start.

**"No production V13 bench runs" — correct for the production binary:**
- The bench PC's `F35_V13/V13_BENCH_OBSERVATIONS.csv` (created 17 Dec, 18:01 local) is an unfilled template.
- The V13 release notes say "not flashed, not bench-tested".
- No raw log of the production V13 binary exists anywhere in the records.

**Where V13 behaviour *was* exercised on the bench:**
- The calibration builds f35cal 4 r2, r3 and r6 (17 Dec). They are compiled on the V13 source, with the V13 order at O=0: about 110,000 slots in S1, S1b, S3, D1 and D2.
- Every HOPDIAG session that sent the factory order.

The operator's recollection of a V13 bench test may refer to these, or to an unrecorded informal test.

## 7. Earlier conclusions preserved, with corrections

| Earlier statement | Status |
|---|---|
| Final findings: "latency grows about one tour per cycle step" | **Refined:** about 10 slots (1.25 tours) per step, timed from the last received packet |
| E2: "the receiver advances on its own clock, roughly one step per 40–50 ms" | **Consistent;** refined to ~39.7 ms with T0 ≈ 40–44 ms |
| V13 release notes: matching aligns the transmitter with the receiver's recovery | **Contradicted** for single-channel recovery |
| Grok: V13 slower in retain-one; exploratory | **Confirmed and explained;** now measured in mechanism, not merely exploratory |
| All preregistered verdicts (row rule, traversal, E2a/E2b, calibration constants) | **Unchanged** |
