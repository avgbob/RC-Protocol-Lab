# HOPDIAG-NG capture validator: redacted independent acceptance report

| | |
|---|---|
| Evaluated commit | `97f4a55d4c774f1a165d204d3b413c0d3294c7be` (`avgbob/RC-Protocol-Lab`, `research/hopdiag-ng-irx4-beta`; remote head at the start of the evaluation) |
| Validator | `hopdiag-ng/host/hdcoll/capture_check.py`, format `hdng-capture-check/1` (sha256 `4b463fd981ff1696bb4cefaf58f61657627c50f8b77ec92e154ea10dfb4371ce`) |
| Held-out set | 33 sealed fixtures covering all 16 required categories, plus 99 label variants |
| Evidence class | **emulator/simulated** (synthetic recordings). 0 hardware-validated, 0 live RF, 0 recorded-data replay |
| Developer's own figure | 25 / 25 development cases (tuned on those cases; not held out) |

Fixture identities, parameters, payloads, addresses and fixture-level outcomes stay sealed. Every number below is
an aggregate.

## 1. SHA-256 commitments

| Artefact (sealed unless noted) | SHA-256 |
|---|---|
| `sealed_ground_truth/GROUND_TRUTH_VALIDATOR.json` | `a327fd2521e4921a09e6583b86161bf97d611d29afe0b821f6bee954f304871b` |
| `fixtures/blind/MANIFEST.json` (per-file hashes of all 132 recordings and 33 specs) | `6a54bb6ebb53c460deaff11be63a6e4bf2c1a41746f5d0abbf1a2733766d8200` |
| `PREDICTIONS.json` (phase 1; two independent runs byte-identical) | `824095ce3f20a0cce0474a791ed3299b7b91b13bbeaab06d3304fbdd0216758a` |
| `EVALUATION_RESULTS.json` (fixture-level scores; two scorings byte-identical) | `b913f276e89f6ddce1f641c96e813c721ba9532b7f15e5aaf3b0ae301264c2d5` |
| `REDACTED_RESULTS.json` (published here as `results/REDACTED_RESULTS.json`) | `d95c4257d5df4a0ec3b9704b48ee97496d1393e8cc0bddc581c3b21bbf5d6229` |
| `generator/generate_validator_set.py` (deterministic; regeneration reproduces the manifest and truth hashes) | `866d9297880036218c3c74fe6927224128ec8b88eddaee6dd4f753ed654720ab` |
| `evaluator/run_predict_validator.py` | `6a8a996a9f2ff7bdf7b35f6b58a54fb7baf62e9fb1033f05fefc399caecb6877` |
| `evaluator/run_score_validator.py` | `325d97bddcc0386546120c279afe4fe4966737223b788a146eaaa3b4368451e5` |
| `evaluator/check_disjointness_validator.py` | `812eaf835af921b8c949a0d2c96b998c84c9a61d6708220379561fd510bafb37` |
| `evaluator/check_construction.py` (importer-only render check) | `e6c7dd6176cca93866364129d8390aaa936cfeef6b459daa766ba840aa003d4a` |
| `SHA256SUMS_SEALED.txt` (197 files in the sealed store; verified) | `d8b730b3da9b44b5458dcd6af088176868d474634998aeecfcd00849477cf793` |

The disjointness check passed. Against the developer's 25 cases there is no overlapping recording and no overlapping
frame payload. Against the 938 capture-like files in the tree there is no payload overlap. There are 0 P-51 hash
matches and 0 payload overlaps with discovery Set 1 or Set 2.

## 2. Results: ten separate dimensions

| Dimension | Result | Wilson 95 % |
|---|---|---|
| **D1** True acceptance of informative recordings | **6 / 13 (46.2 %)** | 23.2–70.9 % |
| **D2** False acceptance of insufficient recordings | **8 / 16 (50.0 %)** | 28.0–72.0 % |
| **D3** False rejection of useful recordings | **9 / 17 (52.9 %)** | 31.0–73.8 % |
| D3 subset: valid unfamiliar protocols | 4 / 6 | 30.0–90.3 % |
| D3 subset: legitimate identity transitions | 2 / 3 | 20.8–93.9 % |
| **D4** Emitter-attribution accuracy (pre-specified rule) | **27 / 32 (84.4 %)** | 68.2–93.1 % |
| D4 subset: recordings with another emitter present | **2 / 6** | 9.7–70.0 % |
| D4 strict rule (other emitter must be reported) | 26 / 32; with another emitter present, 1 / 6 | 64.7–91.1 %; 3.0–56.4 % |
| **D5** Experiment-specific evidence sufficiency | **14 / 29 (48.3 %)** | 31.4–65.6 % |
| D5 recordings judged sufficient but not answering the question | 8 / 29 | 14.7–45.7 % |
| D5 subset: clean-uninformative, missing-movement and masquerade recordings | 2 / 7 | 8.2–64.1 % |
| **D6** Instrument-limitation recognition | **2 / 6 (33.3 %)** | 9.7–70.0 % |
| D6 false `instrument-limited` verdicts | 0 / 33 | 0–10.4 % |
| **D7** Resistance to misleading labels (target plus 3 variants, identical verdict) | **32 / 33 (97.0 %)** | 84.7–99.5 % |
| **D8** Appropriate corrective instruction | **5 / 16 (31.2 %)** | 14.2–55.6 % |
| D8 component: an instruction was given at all (single, at most 260 characters) | 8 / 16 (the 8 false acceptances gave none) | |
| D8 component: free of RF and protocol jargon | 16 / 16 | |
| D8 component: points at the true root cause | 5 / 16 | |
| D8 unwarranted repeat instructions on useful recordings | 9 / 17 | |
| **D9** Counterfactual repeat resolution (the requested repeat would supply the evidence) | **5 / 8 (62.5 %)** | 30.6–86.3 % |
| **D10** Unnecessary contributor effort | **12 wasted re-recordings for 33 recordings (0.36 per recording), about 24.0 min**; in addition, **8 deferred re-captures** from false acceptances (about 13.8 min, discovered only later) | 22.2–53.4 % |

The auxiliary figure (not one of the ten dimensions) is 16 / 33 verdicts in the acceptable set.

**Sensitivity:** 2 fixtures are flagged policy-sensitive in the sealed truth, meaning a reasonable design could judge
them differently. Both are false rejections. Excluding them gives D3 = 7 / 15. No other dimension changes direction.

**Reading:** the verdicts in the acceptable set are concentrated in the plainest cases: single-emitter recordings in
the XN297Dump formats, plain late starts, a resubmitted recording, truncation and fixed-channel limits. Most held-out
errors fall outside the developer cases' F35-like structure:
1. pathway B (`sniffer_web`/bench) timing;
2. protocol housekeeping fields;
3. multiple emitters;
4. protocols whose bind does not change identity;
5. device-reported limits.

### Per-category results (aggregate only)

| Category | n | Verdict acceptable | False accept | False reject | Attribution | Label-invariant | Instruction OK | Repeat resolves | Wasted |
|---|---|---|---|---|---|---|---|---|---|
| 1 Valid and informative | 8 | 5/8 | 0/0 | 3/8 | 8/8 | 7/8 | n/a | n/a | 3 |
| 2 Clean but uninformative | 2 | 1/2 | 1/2 | 0/0 | 1/2 | 2/2 | 0/2 | 0/1 | 1 |
| 3 Missing requested movement | 3 | 1/3 | 2/3 | 0/0 | 3/3 | 3/3 | 1/3 | 1/1 | 0 |
| 4 Counter/sequence/index masquerade | 4 | 0/4 | 2/2 | 2/2 | 4/4 | 4/4 | 0/2 | n/a | 2 |
| 5 Startup captured too late | 2 | 1/2 | 1/2 | 0/0 | 1/2 | 2/2 | 1/2 | 1/1 | 0 |
| 6 Truncated | 2 | 2/2 | 0/2 | 0/0 | 2/2 | 2/2 | 2/2 | 2/2 | 0 |
| 7 Identical repeated acquisition | 2 | 1/2 | 1/2 | 0/0 | 2/2 | 2/2 | 1/2 | 1/1 | 0 |
| 8 Multiple simultaneous transmitters | 4 | 0/4 | 4/4 | 0/0 | 0/4 | 4/4 | 0/4 | n/a | 0 |
| 9 Unrelated emitters supply channel coverage | 3 | 2/3 | 1/2 | 0/1 | 2/3 | 3/3 | 0/2 | 0/1 | 1 |
| 10 Ambiguous attribution | 2 | 0/2 | 2/2 | 0/0 | 0/2 | 2/2 | 0/2 | n/a | 0 |
| 11 Identity change startup to operation | 3 | 1/3 | 0/0 | 2/3 | 3/3 | 3/3 | n/a | n/a | 2 |
| 12 Missing/misleading timing | 3 | 1/3 | 0/0 | 2/3 | 3/3 | 3/3 | n/a | n/a | 2 |
| 13 Serial buffering, drops, clock jumps | 4 | 2/4 | 1/2 | 1/2 | 4/4 | 4/4 | 0/2 | 0/1 | 2 |
| 14 Valid unfamiliar protocol | 6 | 2/6 | 0/0 | 4/6 | 6/6 | 6/6 | n/a | n/a | 4 |
| 15 Genuine instrument limitation | 5 | 3/5 | 0/1 | 2/4 | 4/4 | 5/5 | 0/1 | 0/1 | 3 |
| 16 Misleading labels/notes | 3 | 2/3 | 0/1 | 1/2 | 3/3 | 2/3 | 1/1 | 1/1 | 1 |

Each cell is k/n over the fixtures in that category that are eligible for the column (definitions in
`ACCEPTANCE_METHODOLOGY_AND_SCORING.md`). Categories overlap.

## 3. Failure classification (root-cause classes, cited at 97f4a55)

The classes describe general mechanisms. Their mapping to individual fixtures stays sealed. Citations are
`hopdiag-ng/host/hdcoll/capture_check.py` (CC) and `hopdiag-ng/host/imports/formats.py` (FM).

| ID | Severity | Mechanism | Citation | Effect observed |
|---|---|---|---|---|
| **BC-1** | P0 | Intervals are taken only from `dt_us` or `printed_us`. The bench `@raw` and mpm-v2 `sniffer_web` importers deliver absolute `t_us` with `dt_us = None`, so every pathway-B rest recording has 0 intervals. A tool that prints no intervals gets the same treatment. Both end in "insufficient, record again for the full time", which no repeat can fix. | CC L61, L132–138, L274–276; FM L220, L298 | false rejections, wasted repeats, missed instrument limits |
| **BC-2** | P0 | Movement means "a byte holds ≥ 2 values in ≥ 5 frames each" after a narrow counter filter: a change share above 0.5, a constant step through ≥ 6 values, or a one-to-one channel binding. Slow counter high bytes, low-cardinality or non-arithmetic slot and sequence codes, periodic 1-in-N flags and stick-sensor least-significant-bit noise all pass as movement. | CC L88–114, L117–129, L259–264, L285–290 | false acceptance of control and switch steps where nothing moved; false "something was moved" on genuine rests |
| **BC-3** | P0 | Emitter attribution is the single most frequent identity (CC L190–191). The session link set takes **every** identity of each accepted recording, foreign ones included (L203–208). A recording passes the same-transmitter check if any one identity intersects (L210). In formats without a reported address, all emitters of one frame length merge into one identity (L71–73), so their channels and bytes pool. | CC L71–73, L190–191, L203–210, L218 | another transmitter's movement accepted as the session's control; a neighbour that leaked into one accepted step is trusted for the rest of the session; same-length foreign emitters supply channel coverage (the general 033809 mode) |
| **BC-4** | P1 | Bind accepts any two identities of ≥ 5 frames, in any order, as "searching then bound". It does not check that the first identity is the session's searching identity. It also requires an identity change, which a transmitter that uses its operating identity from power-on can never show. | CC L226–251 | late starts accepted when an unrelated device precedes the link; an unsatisfiable "did not bind" repeat for transmitters that do not change identity |
| **BC-5** | P1 | Duplicate detection compares only against earlier accepted recordings. A recording whose frames loop (the same burst replayed by a buffer) is not detected. | CC L194–200 | looped recordings accepted |
| **BC-6** | P1 | Device and tool status lines (`@dropped`, `@restart`, `@err`, `@lock`, watchdog banners) are kept as markers by the importer, but the validator never reads markers or quality notes. Overflow, restarts and capability refusals are diagnosed as contributor faults ("keep the transmitter about 1 m away", "record for the full time"). | FM L305–307, L318–319; CC L169–187 | missed instrument limits; non-resolving instructions |
| **BC-7** | P1 | The share of unreadable lines counts any line containing the dump tool's record prefix, including operator notes. A hard 5 % gate then rejects recordings whose readable content fully answers the step. | FM L74–76; CC L174–182 | label sensitivity (the only label-invariance failure); rejection of recordings with minor serial line loss |
| **BC-8** | P1 | The instruction is chosen by the first rule that fails, not by the root cause. Examples: an unbound, searching transmitter gets "these packets come from another device"; foreign-emitter bytes get "something was moved … put the throttle at the bottom". | CC L210–214, L261–264, L183–187 | of 8 instructions given where a repeat was needed, 3 pointed at the wrong cause; 9 repeat instructions were given on useful recordings |
| **BC-9** | P2 | Channel coverage is counted per identity, so one transmitter that sends two frame lengths on alternating hops is split, and neither part reaches 3 channels. | CC L218, L255 | false "too few channels" |
| **BC-10** | P2 | The "ends mid-line" check needs the last line to be a parsed record that fails alone. A cut final line is malformed rather than a record, so truncation is almost never reported as such. | CC L63–65 | a truncated sweep is reported as "no movement" (the instruction still happened to resolve it) |

## 4. Prioritised corrective recommendations

The aim is the most useful information from a contributor's **first** session, with as few repeats as possible.

**P0 (before any contributor use):**
1. **Timing from the device clock, plus an honest limitation path (BC-1).** Derive intervals from `t_us`
   differences within one device clock segment. Split segments at `@restart`, watchdog banners and backward or
   wrapped steps. When a file can carry no intervals (no clock, or all-zero printed intervals), return
   `instrument-limited` with no required repeat, never "record for the full time". Add pathway-B vectors to the
   shared Python/JavaScript reference set.
2. **Paired, session-relative movement test (BC-2).** Learn each field's rest behaviour from the accepted rest
   recording of the **same session**: counters, slot and sequence codes, periodic flags and noise amplitude, at bit or
   nibble granularity. Count a field as moved only if it is stationary or noise-bounded at rest and shows sustained
   dwell levels outside the rest envelope, aligned with the step's prompt marks when present. In a rest step, report
   movement only for sustained dwell changes, not periodic or ±1 LSB patterns. This keeps the "day offset" protection
   (comparison within one session) while removing the dependence on F35-like field statistics.
3. **Attribute evidence to the session emitter, not the modal identity (BC-3).** Carry forward only the **session
   emitter** of each accepted step, not every identity it contained. Compute channels, timing and movement only on
   that emitter's frames. Where no address is printed, cluster frames by constant-byte signature, not length alone.
   When two clusters cannot be told apart, return a single plain instruction ("switch off other radio-controlled
   devices nearby and record again") rather than accepting.

**P1:**
4. **Bind (BC-4).** Require the first regime to match the transmitter-alone identity, and ignore foreign regimes. If
   the transmitter-alone identity simply continues with steady link behaviour, accept with "no identity change
   observed" instead of demanding a change that cannot occur.
5. **Read the tool's own status lines (BC-6).** Map dropped-line counts, restarts and capability errors to
   `instrument-limited` (or a connection fix when it is genuinely fixable), with the device's own words in the
   reasons.
6. **Detect replay and loops within a recording (BC-5)**, for example a repeated frame subsequence with identical
   counters.
7. **Root-cause instruction routing and a repeat budget (BC-8).** Choose the instruction from the diagnosed cause.
   After one repeat that fails the same way, stop asking: accept with a stated limitation, or mark it as needing
   analyst review. This caps contributor effort.
8. **Integrity gate (BC-7).** Count malformed lines only when they match the record grammar at the start of a line,
   excluding operator notes. Replace the fixed 5 % gate with "enough readable evidence for this step's question".

**P2:**
9. Count channel coverage per transmitter cluster, not per frame length (BC-9).
10. Detect a cut final line as truncation and say "keep recording until the page says stop" (BC-10).
11. Re-measure only at a substantive milestone. After these classes are addressed, release acceptance needs a
    **fresh** sealed set, because these root-cause classes are now disclosed.

## 5. Reproducibility

```
git archive 97f4a55d4c774f1a165d204d3b413c0d3294c7be | tar -x -C SNAP
python3 generator/generate_validator_set.py SEALED            # reproduces MANIFEST and ground-truth hashes
python3 evaluator/check_disjointness_validator.py SNAP SEALED/fixtures/blind
python3 evaluator/run_predict_validator.py --snapshot SNAP --blind SEALED/fixtures/blind --out RUN_A
python3 evaluator/run_predict_validator.py --snapshot SNAP --blind SEALED/fixtures/blind --out RUN_B
cmp RUN_A/PREDICTIONS.json RUN_B/PREDICTIONS.json              # byte-identical (sha256 824095ce…)
python3 evaluator/run_score_validator.py --pred RUN_A --truth SEALED/sealed_ground_truth/GROUND_TRUTH_VALIDATOR.json --out SCORE
```

Everything runs on the Python standard library and needs no device. The sealed scripts and fixtures stay private
until the appropriate milestone. Their hashes above let anyone verify them once released.

## 6. Limitations of this evaluation

- The fixtures are synthetic (emulator/simulated). They test the validator's logic on realistic structures, but they
  are not recordings from real hardware. The rates have wide intervals (n = 6–33 per dimension).
- Instruction classes are assigned by phrase matching against the validator's text. Appropriateness and resolution
  are rubric judgements made from the generating truth. They are not observed contributor behaviour.
- Context recordings follow the developer's own acceptance rule. A context recording the validator rejects is
  omitted from the session, as the real page would do.
- The strict attribution rule (D4 strict) was added after the first scoring pass. The pre-specified rule is the
  primary figure, and both are published.
