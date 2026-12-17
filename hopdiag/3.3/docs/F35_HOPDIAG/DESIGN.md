# F35 hop-order diagnostic (bench only): design, test matrix, scoring and verification

**Status (hopdiag 3.1, §14; hopdiag 3 preserved).** Built and simulated. **Not flashed, not bench-tested.** Version 3 adds three things: the autonomous full program (Mode F), passive PC logging (USB build, `LOG_FORMAT.md`), and receiver interrogation (Modes X, S, M, §11–13). Operation: `OPERATING.md`. It is not for flight: the throttle byte is always zero. It is not a release. V11 (`7c1116f9`), V12, production firmware, releases, upstream SGF22 and PR #1231 are untouched.

**What it measures.** How the aircraft *receiver* responds to traversal order, timing and identity. It does not measure the factory transmitter's traversal. A result favouring one direction rule is evidence of receiver preference until confirmed with additional stock-transmitter captures.

## 1. Existing diagnostics audited, and what was reused

No radio-operated or autonomous F35 diagnostic existed. Both earlier diagnostics are native-USB console builds driven by a PC.

| Component | Where | Reused as |
|---|---|---|
| V11 F35 driver (PR head) | fork `7c1116f9` | **Base.** Unchanged RF behaviour: W520/P95/D600/R700 flight polls, 3,970 µs slots, payload, PID handling, listen window, bind A0/A1 sequence. All diagnostic code sits under `#ifdef F35_HOPDIAG`. |
| Calibration console r3 | `36d77b8` | Measurement definitions: per-position windows and E/S counts, SEND-to-SEND checks with `micros()` (`per_off50`), TX timeouts, idle-time service bounded by the slot slack. Re-implemented without USB. |
| Anchor-tag diagnostic f35tag 1 | `5cc72d3c` | Run-time hop order as a frequency-rank permutation, rank 0 first, applied at a tour boundary. Surface tag: P0 / anchor / single channel, throttle guard, magnitude ≤ 38. Block validity rules: anchor share ≥ 90 %, same anchor. |
| E03 timer-wrap finding | RECEIVER_REACQUISITION | No callback shorter than V11's. Acquisition polling raised from 25 µs to 50 µs. Controlled gaps returned in chunks of ≤ 30 ms: callbacks must stay below 32,768 µs, because the scheduler doubles them into a 16-bit value. |
| Reproducible build kit | `fwbuild` (F35 upstream-diagnostic work) | Same toolchain. Verified: it rebuilds V11 AETR byte-for-byte (`c47958a6…`). |
| Bridge/controller (Python, PC) | `tagdiag/controller` | `f35cal_core.Console` (serial transport, timestamped raw log) reused unchanged in the **passive** logger (`tools/hopdiag_host/f35hd_logger.py`). The logger never identifies, so it never sends a heartbeat or any other byte. The investigation is run by the firmware. |
| Calibration console USB output | `tag_SGF22.ino` (`F35_cal_put` / `F35_cal_flush`) | Same non-blocking ring and one-64-byte-packet `usb_cdcacm_tx` flush per service call; framework debug prints silenced as in `mkcal.sh` (`mkdiag_usb.sh`). |
| Radio Lua for F35 | none existed | New script `Lua_scripts/f35hd.lua`. |

## 2. Architecture

```
Q X7 Lua (f35hd.lua) --GV7/8/9--> mixes CH14/15/16 --serial--> IRX4 module
     ^                                                            |
     |  FrSky hub sensors AccX, AccY, AccZ (data) + Curr (tag)    | F35 driver (V11) + hooks
     +------------------------------------------------------------+ F35_hopdiag_core.h (no hardware access)
```

Per flight slot the driver calls the core in this order:
1. `slot_begin(pos, micros(), control PID, packet_count)` at FLIGHT_SEND. Also returns the listening channel, a suppression flag and the retune-control channel (X/S/M). Returns the channel, the slot period, a gap, or a tag. Staged changes are applied only at a tour boundary. SEND-to-SEND deviation is checked here.
2. `slot_tx(sent)` after the TX-complete poll.
3. `slot_listen(len, pid, latency bin, status byte)` at LISTEN end. A mid-window check (`F35_FLIGHT_LISTEN_MID`, 350 µs) gives the 2-bin latency. Uses its own decoder copy that also returns the reply PID; the V11 driver discards it.
4. `service()` after the radio is powered down: commands, test progression, scoring in chunks, one hub frame to the radio.

Acquisition cycles also call `service()`, so STOP works during a bind.

**Unchanged on air (traversal tests).** The following are identical across all conditions:
- identity and RF address;
- payload fields: application sequence `packet_count` continues across order changes, session bit, trims;
- transmit power and PID handling (emulator counter);
- receive window, TX-complete polling, and slot timing (unless Mode D).

Only the channel-per-dwell mapping changes, and only at a tour boundary.

**Timing safety.**
- Scoring work per call is capped at about 1,536 sign-flip element operations. The inner loop is 14 instructions per element, so this is about 0.5 ms against about 2.6 ms of slack after LISTEN.
- Telemetry is one hub frame per slot, at most one 4-frame record per 250 ms, and never through MULTI's user-frame queue. That queue reads one entry behind its write index, so the glue writes frames only through the direct path.
- Any SEND-to-SEND deviation over 50 µs is counted and invalidates the trial. Scheduler effects are self-detecting.

## 3. Modes and test matrix

| Mode | Identities | Conditions (counterbalanced, Williams squares) | Rounds (min / default) | Trials | Time at default |
|---|---|---|---|---|---|
| **A** stock reference validation | 08 00 92, 08 00 B1 | ASC, DSC, TABLE | 6 / 12 | 72 | ≈ 6 min + 2 binds |
| **B** discriminator | 08 00 8E, 94, 95, 91, 97 (order shuffled by session seed); optional complementary 93, 8F, 90, 96 as controls | ASC, DSC, TABLE | 6 / 12 | 180 (324 with controls) | ≈ 15 min (27) + binds |
| **C** exhaustive | selected | all six cyclic orders | 10 / 12 | 72 per identity | ≈ 6 min |
| **D** timing | selected, at the selected order | uniform 3,970 µs vs stock-like 3,968/3,988 µs (tour 31,824 µs) | 6 / 12 | 24 | ≈ 2 min |
| **E** phase | selected, at the selected order | starting dwell rotation 0..3 | 8 / 12 | 48 | ≈ 4 min |
| **LIVE** | selected | selected order and timing, continuous 4-s windows | — | — | — |
| **F** full program | 92, B1, then 8E/94/95/91/97 (shuffled); optional controls | all six orders, random permutation per round; then reacquisition 2 × 6 | 6 / 10 | 7 × (60 + 12) | ≈ 40 min + 7 binds |
| **X** TX/RX matrix | selected or REFS (92 + B1) | 16 (tx, rx) cells + 4 suppressed-TX controls, random per round | 3 / 6 (max 7) | 120 per identity | ≈ 9 min (REFS) |
| **S** suppression | selected or REFS | none / all non-anchor / ascending neighbour / descending neighbour; then reacquisition 2 × 4 | 6 / 8 | 40 per identity | ≈ 6 min (REFS) |
| **M** time map | selected or REFS | 2 contexts × 8 offsets × 4 ranks, single probes with baseline re-established between | 2 / 4 | 256 probes per identity | ≈ 7 min (REFS) |
| **T** servo tag (separate) | selected; row 0 (08 00 B1) recommended | fixed order; blocks N / P0 all / N / resident / N / non-resident ×3 / N | cycles 2..16 | — | 27 s per cycle |

- **Trial:** order change at a tour boundary, 256-slot settle (excluded; the time to first reply is measured), then 1,008 measured slots (126 tours, 4.0 s).
- **Fresh binds:** one per identity. Passes = 2 repeats the identities in reverse order with fresh binds, as fresh-bind confirmation.
- **Optional gap probe:** a 32 or 64 ms frozen-schedule gap after each trial, with the time to the first reply recorded.
- **Starting traversal:** sets which design row comes first.
- Traversal and timing are never changed together. Mode D holds the order fixed; Modes A–C and E hold the timing fixed.

The identity matrix was verified independently with `verify_identities.py`, output in `IDENTITY_MATRIX.md`. Every row, sum and prediction in the brief matches. The script reproduces the stock flight addresses (`55 08 00 92 14`, `55 08 00 B1 FD`) and the stock sequences: 08 00 92 ascending = 24-39-55-71, 08 00 B1 descending = 12-57-42-27. TABLE order equals V11's `hopping_frequency` for every row. id1 stays 00; 08 01 92 (RX03) never bound.

## 4. Measurements (per trial; kept separate, never merged into one score)

| Field | Definition |
|---|---|
| scheduled / transmitted | slots, TX-complete timeouts (`txto`) |
| replies | empty (E), status (S), bad, per position 0..7 and per channel |
| **anchor-normalised success** (primary) | replies on the trial's anchor channel ÷ its windows. Not a rate over all slots, since the aircraft replies on one channel. |
| anchor, anchor share, migration | channel with most replies; share ≥ 90 % required; change from the reference anchor flagged and counted |
| reply-channel changes | consecutive replies on different channels |
| PID excess (mod-4 safe) | only consecutive replies on the same channel with ≤ 2 resident windows between them are evaluated; a step outside 1..1+n implies more replies than resident opportunities |
| S/E placement | lock = S share after the anchor's 1st dwell packet minus after the 2nd; SE↔ES pattern changes |
| longest outage | longest run of anchor windows without a reply |
| reacquisition / switch latency | slots from the order switch (or the gap end) to the first reply |
| overruns, timing residual | SEND-to-SEND deviation > 50 µs; largest \|deviation\| |

**Invalid trials:** overrun, TX timeout, < 50 anchor replies, anchor share < 90 %, or migration. They are excluded from paired comparisons. A round contributes a pair only if both trials are valid and share one anchor.

## 5. Scoring (pre-registered)

- **Unit:** the round (one trial per condition). Statistic: paired difference of anchor success in ‰.
- **Test:** sign-flip permutation. Exact for n ≤ 14; otherwise Monte Carlo with 16,384 draws.
- **Intervals:** t-intervals at 90 % and 95 %.
- **Equivalence margin:** δ = 3 percentage points (anchor success).
- **Per contrast:** INVALID if n < 6 (an exact sign-flip test cannot reach p < 0.05 below that). Otherwise SIG± if p < 0.05; EQUIV if \|mean\| + CI90 < δ; else INCONCLUSIVE. Secondary contrasts are Holm-adjusted.
- **Mode A:**
  - **VALIDATED** only if the one-sided combined factory test {d(92), −d(B1)} has p < 0.05, the 92 mean favours ASC, the B1 mean favours DSC, and neither identity is significant against its factory order.
  - Otherwise **GENERIC** if the unsigned ASC−DSC test is significant (the same direction for both, so not identity-specific).
  - Otherwise **NOT VALIDATED – EQUIVALENT** (combined CI inside ±δ) or **NOT VALIDATED – INCONCLUSIVE**.
  - If Mode A is not validated, the radio reports that telemetry-based factory-order identification is not validated.
- **Mode B:**
  - Combined statistic: mean of s·d over the five discriminators, where s = +1 if the parity rule predicts ascending.
  - **FAVOURS PARITY** / **FAVOURS ROW** need p < 0.05 and at least ¾ of the valid identities agreeing.
  - **FAVOURS NEITHER**: the combined 90 % CI lies within ±δ, and identity effects are absent or all in one generic direction (flagged).
  - Otherwise **INCONCLUSIVE**; **INVALID** if fewer than 3 identities are valid.
  - Flags: generic preference; Mode A status in this power session (not run / validated / not validated); complementary-control failure (a significant complementary identity against the prediction both rules share).
- **Modes C, D, E:** all pairwise contrasts, Holm-adjusted. DIFFERENCES / ALL EQUIVALENT / INCONCLUSIVE / INVALID.
- No winner is forced. INCONCLUSIVE and INVALID are first-class outcomes.

## 6. Radio interface

- **Radio → module.** GV7, GV8, GV9 are mixed 100 % onto CH14, CH15, CH16: command, argument, sequence.
  - Levels: GV = −1024 + 128·k for k = 0..16. EdgeTX sends ch = 1024 + 0.8·out, which the module decodes to the nearest level with a ±35-count tolerance.
  - A command executes when the sequence level changes and all three are stable for 3 samples (once per tour).
  - The module echoes the sequence. The script resends after 3 s without an echo.
  - START requires the throttle stick low.

  | Code | Command | Code | Command |
  |---|---|---|---|
  | 1 | mode | 9 | START |
  | 2 | identity | 10 | STOP |
  | 3 | order | 11 | RESET |
  | 4 | timing | 12 | RETRY |
  | 5 | rounds | 13 | resend |
  | 6 | complementary | 14 | rebind own ID |
  | 7 | passes | 15 | calibration record |
  | 8 | gap | | |
- **Module → radio.** FrSky D-hub user frames. These are standard sensors on any EdgeTX or OpenTX 2.3, with no Lua-pipe dependency.
  - AccX, AccY, AccZ carry three 16-bit data words; Curr carries the tag, sent last.
  - Tag = type(4) | check(4) | seq(7). Check = (type + seq + all nibbles of the 3 words) mod 16.
  - A MAGIC record (12345, −12345, 4321) lets the script find each sensor's scaling, so precision handling in the radio does not matter.
  - Record types: 0 STATUS, 1 STATUS2, 2–4 TRIAL A/B/C, 5–6 contrast, 7 VERDICT, 12 VERDICT2 (generic mean, combined CI90, generic p), 8–9 per-condition means, 10 tag block, 11 live, 15 MAGIC.
  - After a session, the module cycles through the verdict (every 4th second), contrasts, per-condition means and the last 256 trials, so missed frames are recovered without a PC.
- **Script pages** (NEXT/PREV/ENTER/EXIT):
  1. SETUP: mode, identity, starting order, timing, rounds, complementary, passes, gap, SD log, START / STOP / RESET / RETRY / OWN ID / CALIB.
  2. RUN: state, identity with row and both predictions, order and timing, progress bar, live anchor success, bind time, errors, command echo.
  3. TRIALS: newest first, with reason codes.
  4. PER CANDIDATE: n, mean anchor success, lock, outage, migrations per condition.
  5. RESULT: verdict, mean ± CI90, p, flags, contrasts, "not factory proof".
- **Optional SD log:** `/LOGS/f35hd.csv`, one line per received record. It is not required for results.

## 7. Resources

| | HOPDIAG3 (radio only) | HOPDIAG3_USB (+ PC log) | V11 AETR |
|---|---|---|---|
| text / data / bss | 46,296 / 2,032 / 10,248 B | 79,484 / 3,648 / 13,360 B | 115,652 / 2,024 / 2,632 B |
| RAM used / free for stack | 12.0 / 8.2 KB | 17.0 / 3.4 KB | 4.7 KB |
| core state `hd::C` | 8.2 KB, including 192 stored trials × 18 B, mode X/M cells (1.7 KB) | same + 2 KB USB ring | — |

- Both builds compile only SGF22 and Bayang (Bayang keeps MULTI's hub user-frame code). The USB build is larger because of the board package's USB/debug core and the debug-forced XN297Dump protocol.
- The trial ring was reduced from 256 to 192 so that the USB build leaves 3.4 KB of stack. Scoring needs one identity's trials at a time, and START refuses a configuration that would not fit (`TOO MANY TRIALS`). The PC log keeps every trial.
- USB log rate: about 6 KB/s, mostly one `W` line per tour. The flush capacity is 16 KB/s (one 64-byte packet per slot).
- Radio script: 17.2 KB source; parses under Lua 5.2 (EdgeTX) and 5.3.

## 8. Verification done (offline)

- **Compile-out proof.** The diagnostic branch built without `F35_HOPDIAG` gives `c47958a66827f7354a88a8c58f958809302f42d0460d2cdb738d9bc67eafa14d`, byte-identical to the V11 AETR release. This includes the XN297 control-PID hook, which compiles only under `F35_HOPDIAG`.
- **Callback returns** (disassembly of `SGF22_callback`): bind polls 50 µs (V11: 25), first flight poll 520 µs, mid-window 350 + 350 µs (V11: one 700 µs window), gaps ≤ 30,000 µs. No return is shorter than V11's.
- **Build logs:** 0 warnings, both builds.
- **End-to-end simulation** (`tools/hopdiag_sim/out/sim_regression.txt`, **100/100 checks**). The real Lua script drives the real core through the EdgeTX encodings. Covered:
  - everything in version 2: identities, permutations, Modes A–E, invalidation, bind errors, telemetry loss, live mode, servo tag;
  - Mode F for parity-rule and row-rule receivers: both parts correct, 336 trials, 84 reacquisition trials kept separate, 6 orders × 7 identities, independent-analyzer agreement;
  - Modes X, S and M through the radio: verdicts, all cell summaries delivered, analyzer agreement;
  - REFS refused outside X/S/M.
- **Independent analyzer cross-check** (`f35hd_analyze.py`, separately written). For every simulated log it rebuilds every trial from the per-slot `W` records, re-pairs and re-tests every contrast, and re-derives every verdict. The first run caught a real defect: reacquisition trials began measuring mid-tour. Fixed, and all logs now agree.
- **Verdict rates, steady-state modes**, regenerated with the final core (`tools/hopdiag_sim/power_results.txt`). Correction: the version-2 table was produced **without** the between-window drift it named. Drift (SD 0.016 per 1000 slots) is now actually applied:

  | Mode | Simulated receiver | Outcomes |
  |---|---|---|
  | A | null (60 seeds) | NOT VALIDATED 56, VALIDATED 4 (6.7 %, α = 5 %) |
  | A | 2 pp factory preference | VALIDATED 17, NOT VALIDATED 3 |
  | A | 4 pp factory preference | VALIDATED 20 |
  | A | 4 pp generic ascending | GENERIC 20 |
  | B | null | NEITHER 18, INCONCLUSIVE 2, false rule claims 0 |
  | B | 2 pp parity / row preference | PARITY 20 / ROW 19 (NEITHER 1) |
  | B | 4 pp generic | NEITHER 20 |
- **Verdict rates, receiver interrogation** (`out/xsm_power_results.txt`, final core; both stock identities unless noted):

  | Mode | Simulated receiver | Outcomes |
  |---|---|---|
  | X | null | NONE 20/20 |
  | X | stray replies, 5 % of anchor-channel windows, independent of TX | INCONCLUSIVE 20/20, never RESPONSIVE (the suppressed-TX controls absorb them) |
  | X | factory-next listener (answers 2–3 slots after an anchor reply) | NONE 8, RESPONSIVE 2: X probes one fixed time per dwell; time structure is M's job |
  | M | null | NO NEIGHBOUR REPLIES 20/20 |
  | M | factory-next listener, 10 % | MATCHES FACTORY 9, INCONCLUSIVE 11 |
  | M | factory-next listener, 30 % | MATCHES FACTORY 20/20 |
  | M | ascending-next listener for both identities | SAME DIRECTION (generic) 20/20, never MATCHES |
  | M | factory-next 30 %, 92 alone / B1 alone | ASC 7 / DESC 6 of 10, rest INCONCLUSIVE |
  | S | null (100 seeds) | EQUIVALENT 65, INCONCLUSIVE 21, FLIPS 7, GENERIC 7 |
  | S | generic 8 pp ascending-order preference, no suppression effect | EQUIVALENT 15, INCONCLUSIVE 3, GENERIC 2, FLIPS 0 |
  | S | factory-next checker, 4 pp / 8 pp | FLIPS WITH FACTORY DIR 20/20 each |

  The two S tests are calibrated: under the null, P(p < 0.05) is 0.060 and 0.050 with drift, and 0.045 and 0.055 without (200 seeds each). However, S can make either of two effect claims, each at 5 %. **About one null session in ten claims some suppression effect**, so a single S session that FLIPS needs a replication session before it is taken as information about factory direction. M's FACTORY rule is one-sided and requires both identities to point the right way; it was never seen under the null or the generic model.
  These are models chosen to exercise the decision rules. They are not predictions of how the SAYZON receiver behaves.

## 9. Not verified: must be checked at the bench before trusting results

1. The radio creates AccX, AccY, AccZ and Curr from the module's hub frames ("Discover new sensors"), and the MAGIC calibration succeeds.
2. GV7–9 as mix sources produce the expected channel levels. The RUN page's command echo confirms each command.
3. The script's memory use on the Q X7.
4. Whether the aircraft accepts fresh binds of the synthetic identities without being power-cycled. The Dec 14 rebind D did. If not, the script shows "BIND: CYCLE AIRCRAFT".
5. Service timing on the STM32, now including log formatting in the USB build. Any overrun is counted, logged (`O` line) and invalidates the trial. Check the `H` lines' overrun counter after the first minutes.
7. USB build: the logger sees lines; the `H` line's drop counter stays at 0 while the logger runs.
8. Mode X retune: the RESULT page's `retune ok` flag. Without it, null X cells are not interpretable (§13).
6. Return to the normal identity: OWN ID rebinds the module's RxNum identity. Re-flash V11 after testing.

## 10. Interpretation limits

- The 15 Dec A/B bridge session (row 3, table vs ascending) found no difference in reply rate, reply channel or status share. Steady-state telemetry may therefore show no order effect at all. In that case Mode A reports NOT VALIDATED, and Mode B cannot discriminate the rules from telemetry.
- Replies are generated on one channel. Control accepted on other channels without a reply is invisible to every telemetry measure. Mode T (servo by video) is the only test of that, and it is reported separately.
- A favoured rule in Mode B is receiver preference. It informs Pascal's question only if Mode A first validates against both stock transmitters, and it remains unconfirmed for rows 1–3 until stock captures of those rows exist.

## 11. Autonomous program and logging (version 3)

**Mode F (FULL)** runs the whole investigation after one START, with no PC involvement:

- **Identities:** the stock baselines 08 00 92 (row 4) and 08 00 B1 (row 0) first, then the five discriminators 8E/94/95/91/97 (rows 0–4) in seeded random order. Optional complementary controls follow.
- **Orders:** for each identity, all six cyclic orders in a fresh random permutation every round. Rounds default to 10. The seed is in the `C` line.
- **Invalid trials** (overrun, TX timeout, < 50 anchor replies, anchor share < 90 %, migration) are repeated within their round, up to three attempts. All attempts stay in the log.
- **Reacquisition block** after the steady rounds: 2 probes per order, randomized. Each probe settles on the order, freezes the schedule for 64 ms, then measures slots to the first reply and a 256-slot post-gap window.
- **Separation:** reacquisition trials are flagged and never enter steady-state contrasts. Acquisition (A0 cycles to the bind answer, slots to the first reply, initial anchor) is reported per bind in `B`/`A` lines and on the RUN page.
- **Scoring:** primary asc−desc per identity (unadjusted, pre-registered), asc−table and desc−table (Holm), all 15 order pairs (Holm). Part A (stock directions) and Part B (parity vs row) verdicts use the rules of §5. Inconclusive stays inconclusive.

**Standalone and logged at once.** The radio receives the compact summary as before: status, trials, contrasts, verdicts, cells; resent until reset. The USB build also streams the full record (`LOG_FORMAT.md`):
- per-slot TX/RX channels, intervention, reply code, reply PID, latency bin and status byte;
- control PID and payload sequence;
- SEND-to-SEND deviation;
- per-trial and per-probe summaries; binds, acquisitions, migrations, overruns, commands and configuration.

A connected PC only records. The firmware does not wait for it and accepts nothing from it.

## 12. Receiver interrogation (Modes X, S, M)

All three keep the identity, payload, sequence, control PID, slot timing and V11 receive window. They change only the listening channel, whether a packet is keyed, or the channel of single packets. With Ident = REFS they run on both stock identities, in seeded random order, so the factory direction is known for each.

**X — independent TX/RX channel probing.** On the second packet of the dwell on TX rank *t* (anchor-relative), the module listens on rank *r*. That gives 16 (t, r) cells plus 4 controls: TX suppressed, listened on the anchor, which measures anything heard on the anchor that the TX did not cause.
- 20 conditions per round, random order, 63 probe windows per trial; 6 rounds ≈ 9 min for both identities.
- A cell counts as **responsive** if it has ≥ 3 replies and exceeds its control at one-sided z > 2.71 (Bonferroni over 15 cells).
- **None** means every non-anchor cell's one-sided 95 % upper bound is below 2 %.
- **Retune-path control:** the anchor/anchor cell is received after writing RF_CH to the opposite channel and back, during the TX→RX turnaround. It is compared with anchor second packets on the normal path. "Retune ok" requires equivalence within ±5 pp; "deficit" means significantly lower.
- Row 0 (08 00 B1) is in the REFS plan. Its spacings of 15 MHz avoid the 16 MHz intra-row aliasing hypothesis. Row 4 (08 00 92) is the other factory reference.

**S — non-anchor packet suppression.** Four conditions at the base order:
- 0: none;
- 1: every non-anchor rank;
- 2: the anchor's ascending neighbour only;
- 3: the anchor's descending neighbour only.

A suppressed packet is built, counts in the sequence and advances the control PID. The radio is powered for TX with an empty FIFO, so nothing is keyed. The module still listens on that channel and records anything heard as a spontaneous-emission control.

Each trial keeps every steady measure (anchor success, PID excess, S/E placement and phase changes, latency, gaps ≥ 4, longest outage, channel changes, migrations). A reacquisition block runs per condition.
- **Primary contrast:** suppress-descending minus suppress-ascending.
- **Validation:** is that contrast significant with opposite signs for 92 (factory ascending) and B1 (factory descending)? The test is two-sided, because no rule says in advance which sign a factory-following receiver would produce. Equivalence ±3 pp.
- The analyzer gives the same contrasts for the non-success measures from the log.

**M — channel/time response map.** Between probes the module re-establishes a baseline: at least 16 tours on the anchor, the same anchor channel, and anchor reply rate ≥ half the acquisition rate. Otherwise it re-acquires.
- It then arms on the next confirmed anchor reply. In context 1 that is the first reply after a 32 ms frozen gap, i.e. after an interruption.
- Exactly *k* = 1..8 slots later, one packet is transmitted and received on rank *c* (0..3, anchor-relative). It is the payload, sequence and PID that slot would carry anyway. The next 8 tours measure the effect on the anchor.
- 64 cells (2 contexts × 8 offsets × 4 ranks), shuffled each round, ≈ 0.85 s per probe. A probe with an overrun or TX timeout is repeated. A migration after a probe triggers re-acquisition.
- **Validation:** replies at the ascending (A) vs descending (B) neighbour, pooled over offsets and contexts: z_92 = z(A − B) for 92, z_B1 for B1.
  - **MATCHES FACTORY**: Stouffer (z_92 − z_B1)/√2 > 1.645, with z_92 > 0 and z_B1 < 0.
  - **CONTRADICTS**: the mirror image.
  - **GENERIC**: |(z_92 + z_B1)/√2| > 1.96.
  - **NO SIGNAL**: neighbour replies below 3 % (one-sided 95 %) for both identities.
  - Otherwise **INCONCLUSIVE**.
- The per-cell table (offset × rank × context) is on the CELLS page and in `cells_M_*.csv`, for checking whether responsive channels move with elapsed time, interruption or reacquisition.

None of X, S or M uses the parity or row rules. Discriminator identities can be run alone (one identity), but then the verdicts report a direction only (M: ASC/DESC NEIGHBOUR; S: GENERIC), never a rule.

## 13. Hardware limits (documented rather than measured around)

- **CE is tied high** on the 4-in-1 STM32 modules (`NRF_CE_on/off` are empty). Mode changes happen only through CONFIG writes, so RF_CH can be rewritten only in TX standby-II, before the RX switch.
  - Cross-channel listening relies on the nRF24 relocking its synthesizer during the 130 µs TX→RX settle. Per the datasheet it relocks at every TX→RX switch.
  - The only transmitter on the bench is the receiver, and it answers on the channel it heard. Reception after a TX on a *different* frequency therefore cannot be verified end to end.
  - The detour control verifies only that RF_CH writes during the turnaround do not cost anchor replies.
  - **A null X cell (no replies) is interpretable only if "retune ok" is shown, and even then rests on that datasheet property.**
- **Reply latency** has two bins (≤ 350 µs or 350–700 µs of the window), from the mid-window RX_DR check. The receiver's reply time is not resolved more finely, and the 130 µs RX settle precedes both bins.
- **Reply PID** is 2 bits. Steps are interpretable only between replies at most two resident windows apart (`pid_profile` in the analyzer). Longer gaps are reported as ambiguous modulo 4.
- **Suppressed windows** listen with the receiver unprompted. A reply heard there is recorded as `R`, not attributed to a packet.
- **Software polling resolution:** TX completion is detected at 520 µs (fallback 600 µs), so the start of every window is known only to that resolution. `dev` gives each SEND's deviation from schedule; anything over 50 µs invalidates the trial or probe.
- **Factory traversal:** no mode measures the factory transmitter. S and M can show that a receiver response tracks the known direction of the two stock identities. Extending that to other rows needs stock captures of those rows.

## 14. Version 3.1 (separate build; HOPDIAG3 preserved unchanged)

HOPDIAG3 (branch `diag/f35-hopdiag-20261217`, binaries `80665b41…` / `94ca9c03…`) is unchanged. HOPDIAG3.1 is built from `diag/f35-hopdiag31-20261217`. The changes are confined to Modes X and M; the glue, scheduling and logging paths are the same code. Version string `hopdiag 3.1`.

**X: frequency-matched controls.** Each of the 16 cells (TX rank *t*, RX rank *r*) has its own control: the same transmit slot (second packet of the dwell on *t*), TX suppressed, listening on the same frequency *r*.
- That gives 32 conditions, shuffled per round. A cell is tested only against its own control: ≥ 3 replies, one-sided z > 2.71, Bonferroni over 15 cells.
- Cost: 32 × 568 slots per round, ≈ 72 s per identity. At most 4 rounds fit the trial store (≈ 9.7 min for both stock identities); fewer, fully matched rounds, as requested. RAM +144 B.
- Why it matters: a stray signal on one neighbour frequency, independent of TX, made HOPDIAG3 report RESPONSIVE in 10/10 simulated sessions (anchor-only controls). 3.1 reports INCONCLUSIVE.
- **Retune check:** non-inferiority. The detour path is "ok" if it is at most 10 pp worse than the normal path (one-sided 95 %); "deficit" if significantly worse. Simulated: ok 20/20 under the null. A 15 %, 50 % or 90 % loss on the retune path gives no "ok" and DEFICIT in 10/10.
- **Cross-channel artefacts remain an explicit alternative.** No suppressed-TX control can exclude an ordinary reply on the TX channel being received while listening on *r* (leakage, aliasing, image). For every responsive cell the analyzer reports the same-slot reply rate on the TX channel itself and the ratio. It states this alternative whenever that channel had replies. Simulated leakage of 10 % gives RESPONSIVE, with every cell flagged.
- **Missing replies are not evidence against acceptance.** A cell with no replies says only that nothing was heard. The radio label is "X: NO OFF-ANCH REPLIES".

**M: isolated variant.** SETUP "M var" (the Compl item) = **isolated**: the slots between the arming reply and the probe are suppressed through the existing suppression path.
- Kept: slot timing; payload sequence and control PID advance as if sent; the module listens on the scheduled channels (`S` windows: anything heard is logged).
- Logged: the `C` line (comp = 1) and every `P` line (last field). **Continuous** (default) is unchanged from HOPDIAG3. Run one session of each.
- **Offset-1 check** (no intervening slot in either variant): `f35hd_analyze.py LOG_continuous LOG_isolated` tests each (context, rank) cell at k = 1 with Fisher exact and Holm. "No significant difference" is reported as consistency, not identity. A significant difference means the sessions differ for reasons other than isolation (drift, receiver state, bench).
- **Offsets 2–8:** isolated minus continuous neighbour-reply rate, with CI and Holm.
- **Not implemented: frozen logical state** during the suppressed interval. The driver derives the payload sequence and the hop position from one counter (`packet_count`). Freezing the sequence would either shift the traversal in time or break the sequence/channel relation the receiver normally sees. Freezing only the PID would expose half the state and could be mistaken for the full option.
  - A future variant would freeze `packet_count` and the PID together, and resume the traversal from the frozen position after the probe, i.e. time-shifted. It needs a matching change in the core's slot-position bookkeeping (pos would no longer equal `packet_count & 7` after resumption), the logger and the analyzer.

**Analyzer.**
- Accepts several logs.
- Rebuilds Mode M probes from the slot records: probe channel and reply class; the arming reply k slots earlier on the anchor; the intervening windows (all `n` continuous, all `S` isolated).
- Ends with a per-session reconstruction status: **COMPLETE** (every trial/probe rebuilt, no log gaps), **PARTIAL** (log gaps), **NOT RECONSTRUCTED** (live/tag monitoring: windows not tour-aligned). The verdicts of not-reconstructed sessions are stated as not independently verified.
- Reads HOPDIAG3 logs (anchor-only controls) as before.

**Verification (3.1).**
- Simulator regression: 119/119 (`tools/hopdiag_sim/out/sim_regression.txt`). Covers all version-3 checks and the 3.1 additions: matched controls absorb neighbour-channel strays; leakage reported RESPONSIVE with the alternative named; retune non-inferiority under the null; both M variants through the radio and labelled; every probe of both variants rebuilt from slot records; offset-1 Fisher/Holm test; per-session reconstruction status.
- Verdict rates (`out/xsm31_power_results.txt`, 4 rounds, drift on):

  | Mode | Simulated receiver | Outcomes |
  |---|---|---|
  | X | null | NO REPLIES 20/20 |
  | X | strays on the anchor channel | INCONCLUSIVE 20/20 |
  | X | strays on one neighbour channel | INCONCLUSIVE 19, RESPONSIVE 1 (3 core: RESPONSIVE 10/10) |
  | X | anchor-reply leakage 10 % | RESPONSIVE 20/20, each cell flagged as a possible reception artefact |
  | M | null, continuous / isolated | NO SIGNAL 20/20 each |
  | M | factory-next listener 30 %, continuous / isolated | MATCHES FACTORY 20/20 each |
  | M | ascending listener for both, continuous / isolated | GENERIC 20 / GENERIC 18, INCONCLUSIVE 2 |

- Mode M continuous on the 3.1 core gives verdicts and means identical to the 3 core for 20 seeds: the variant switch does not touch the default path.
- These receiver models exercise the decision rules; they do not predict the SAYZON receiver. None of them makes the receiver's response depend on intervening packets. Whether isolation changes anything is for the bench to show.

**Resources and timing.**

| | HOPDIAG31 | HOPDIAG31_USB |
|---|---|---|
| text / data / bss | 46,280 / 2,032 / 10,392 B | 79,460 / 3,648 / 13,504 B |
| RAM used / free for stack | 12.1 / 8.1 KB | 17.15 / 3.33 KB |

- No callback, poll or RF path changed: the glue file is identical to HOPDIAG3.
- Built without `F35_HOPDIAG`, the branch is byte-identical to the V11 AETR release (`c47958a6…`).
