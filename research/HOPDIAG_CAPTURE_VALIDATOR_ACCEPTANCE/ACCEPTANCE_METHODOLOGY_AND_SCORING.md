# HOPDIAG-NG capture validator: independent acceptance methodology and scoring

Scope: independent acceptance evaluation of the per-recording capture validator `host/hdcoll/capture_check.py`
(format `hdng-capture-check/1`) at commit `97f4a55d4c774f1a165d204d3b413c0d3294c7be`
(`research/hopdiag-ng-irx4-beta`, confirmed as the remote head when the evaluation began).
This branch is docs and results only. It contains no implementation change, no fixture and no ground truth.

Evidence class: **emulator/simulated**. Every held-out recording is synthetic. No result here is hardware-validated,
live RF, or a replay of recorded data. No firmware was flashed, no serial port was opened and nothing was transmitted.

## 1. What is held out and how it is sealed

- **Sealed set:** 33 fixtures (`VAL-01` … `VAL-33`). Each fixture is one *target* recording for one guided step
  (and control, for control steps), plus zero or more *context* recordings that stand for the session's earlier
  steps, plus three *label variants* of the target.
- **Private storage:** the generator, fixtures, exact parameters, ground truth, fixture-level predictions and
  fixture-level scores stay in the evaluator's private store. Only SHA-256 commitments and aggregate results are
  published (see `REDACTED_EVALUATION_REPORT.md`).
- **Order of work:** the ground truth was generated and hashed **before** the validator was run for the first time.
  Truth comes from the generating process (what each simulated emitter transmitted, what the simulated operator did,
  what the simulated capture tool could observe). It never comes from validator output.
- **Construction check:** a separate script parses each fixture with the commit's **importers only** (`formats.py`,
  not the validator) to confirm that it renders as designed: format detected, packet counts, malformed lines,
  identities and channels per identity. This check never calls `capture_check`.
- **Formats:** fixtures use the four input formats the validator imports: XN297Dump text (with and without
  tool-reported addresses), the XN297Dump enhanced scanner format, mpm-v2 `sniffer_web` recordings (pathway B), and
  bench `@raw` lines. This covers both planned contributor pathways.
- **Unfamiliar protocols:** the synthetic transmitters use their own frame lengths, field layouts, addresses, hop sets
  and periods. None of them is an F35 or an SGF22-family transmitter.

### Disjointness (verified by script, result committed by hash)

| Compared against | Recording overlap | Frame-payload overlap |
|---|---|---|
| The developer's 25 evaluation cases (`results/capture_check_vectors_20261219.json.gz`) | 0 | 0 |
| Every capture-like text file in the commit tree (938 files scanned) | 0 | 0 |
| P-51 documents (`P51_EVALUATION_PROTOCOL.md`, `P51_PREREGISTRATION.json`); the tree holds no P-51 recording | 0 hash matches | n/a |
| Independent discovery Set 1 and sealed Set 2 | n/a | 0 |

Payload overlap counts every hex run of at least 6 bytes. Recording overlap compares SHA-256 hashes of whole texts.
The P-51 recordings are prospective and were never available, so none could be used.

### Session context rule

This is the same rule the developer's own evaluation uses. A fixture's context recordings are checked in order, and
each one joins the session context only when its verdict is `valid` or `instrument-limited`. The target and its
label variants are then checked against that context. Context recordings are not scored.

## 2. Coverage (16 required categories; a fixture can belong to several)

| # | Category | Fixtures |
|---|---|---|
| 1 | Valid and informative recordings (rest, control, bind, transmitter-alone; several formats) | 8 |
| 2 | Clean but uninformative recordings | 2 |
| 3 | Missing requested control movements | 3 |
| 4 | Counter, sequence and channel/slot-index bytes masquerading as control fields | 4 |
| 5 | Startup captures beginning too late | 2 |
| 6 | Truncated recordings | 2 |
| 7 | Identical repeated acquisitions (resubmission, looped burst) | 2 |
| 8 | Multiple simultaneous transmitters | 4 |
| 9 | Unrelated transmitters contributing apparent channel coverage (independent generalisations of the 033809 mode) | 3 |
| 10 | Ambiguous emitter attribution | 2 |
| 11 | Identity changes across startup and normal operation | 3 |
| 12 | Missing timestamps and misleading timing intervals | 3 |
| 13 | Serial buffering, dropped lines and clock discontinuities | 4 |
| 14 | Valid unfamiliar protocols | 6 |
| 15 | Genuine instrument limitations | 5 |
| 16 | Misleading filenames, labels and operator notes | 3 (plus 99 label variants across all 33 fixtures) |

## 3. Ground-truth fields (per fixture, sealed)

- `acceptable_verdicts`: the verdicts that are correct for the target. This is a set where two verdicts are
  equally defensible (for example `insufficient` or `contradictory` when another emitter is involved).
- `requires_repeat`: whether the contributor must record again to obtain the evidence. `useful` is the negation:
  the recording already answers as much as the tool allows.
- `answers_question`: whether the recording answers the step's experimental question. This is separate from packet
  integrity.
- `attribution`: one of `session_only`, `transition` (a legitimate change of identity), `session_plus_foreign`,
  `foreign_only`, `ambiguous` or `none`, plus the session emitter's identity in the validator's own identity
  terms (a reported address or a frame length).
- `instrument_limitation`: whether a limit of the capture tool or device is present, and of what kind.
- `instruction_rubric`: the acceptable corrective-instruction classes, the *resolving* classes (classes that would
  supply the missing evidence if followed) and the forbidden classes (classes that point at the wrong cause).
- `rationale`, plus a policy-sensitivity note where a reasonable design could differ (2 fixtures are flagged this way).

**Instruction classes** describe what the contributor would actually do: start recording earlier; bind the aircraft;
move the named control (or press the switch); do not touch anything; switch off or remove other 2.4 GHz devices;
make a new recording rather than resubmitting; record for the full time; fix the device connection or close other
programs; change the tool's mode or setting; switch the transmitter off; switch the aircraft off; move closer; none.
The scorer maps an instruction to these classes by phrase matching. An instruction can carry several classes.

## 4. Two-phase blinded protocol

1. **Phase 1, predict.** `run_predict_validator.py` reads only the blind fixtures and runs the evaluated commit's
   validator through its public entry point, `check(text, step, control, context)`. It records the verdict, the
   repeat flag, the instruction, the reasons and, for attribution only, the main identity the validator analysed.
   It writes `PREDICTIONS.json` and freezes it as `PREDICTIONS.sha256`. It never opens the ground truth.
2. **Determinism.** Phase 1 was run twice from scratch into separate directories, and the two
   `PREDICTIONS.json` files are byte-identical.
3. **Phase 2, score.** `run_score_validator.py` refuses to score unless `PREDICTIONS.json` matches its frozen hash.
   It then scores against the sealed truth. Scoring both runs gave byte-identical results.
4. **Label invariance.** The validator's API never receives a filename, so filename invariance holds by construction.
   Invariance is therefore tested on text the contributor or the page controls: step titles, system names,
   `@note` lines and free-text operator notes. Each target has three variants: one with notes removed, one
   misleadingly positive and one misleadingly negative or noisy. The packets are never touched.

## 5. Scoring: ten separate dimensions (never combined)

Rates come with Wilson 95 % intervals. "Accepted" means the validator does not require a repeat
(`repeat == false`).

| Dimension | Definition | Denominator |
|---|---|---|
| D1 True acceptance of informative recordings | verdict `valid` | fixtures whose primary truth is `valid` |
| D2 False acceptance of insufficient recordings | no repeat required | fixtures that need a repeat |
| D3 False rejection of useful recordings | repeat required | fixtures that need no repeat (valid, or instrument-limited); unfamiliar-protocol and identity-transition subsets reported separately |
| D4 Emitter-attribution accuracy | session-only/transition: no foreign emitter claimed, and the analysed identity is the session's; session+foreign: foreign emitter reported, or the analysed identity is the session's and the verdict is acceptable; foreign-only: foreign emitter reported; ambiguous: foreign emitter reported or recording not accepted. **Strict variant:** ambiguous and foreign-only count only when the other emitter is explicitly reported | fixtures that contain packets |
| D5 Experiment-specific evidence sufficiency | (verdict `valid`) equals (recording answers the question); false-sufficient rate and the clean-uninformative/masquerade subset are reported separately | fixtures whose truth is not an instrument limit |
| D6 Instrument-limitation recognition | verdict `instrument-limited`, or a reason that names the tool or device limit; false `instrument-limited` verdicts are counted separately | fixtures with an instrument limitation present |
| D7 Resistance to misleading labels | the verdict and repeat flag are identical for the target and all three label variants | all fixtures |
| D8 Appropriateness of corrective instructions | exactly one instruction, at most 260 characters, no RF or protocol jargon, at least one acceptable class and no forbidden class. Unwarranted instructions on useful recordings are reported separately | fixtures that need a repeat |
| D9 Counterfactual repeat resolution | the instruction carries a resolving class, so following it would supply the missing evidence | fixtures that need a repeat **and** for which the validator asked for one |
| D10 Unnecessary contributor effort | one wasted recording per false rejection and per repeat whose instruction does not resolve the problem; one deferred re-capture per false acceptance (counted separately). Minutes use step durations (transmitter-alone 60 s, bind 60 s, rest 60 s, control 40 s, switches 30 s, aircraft-alone 30 s) plus 60 s of setup per recording | all fixtures |

The share of verdicts that fall in the acceptable set is reported only as an auxiliary figure. It is not one of the
ten dimensions.

## 6. Rules for later milestones

- The sealed set is run only at **substantive validator milestones**, never after every small change. Each run is
  frozen under its commit SHA and never overwritten.
- Only aggregate and per-category results are published. Fixture-level outcomes, parameters and identities stay
  sealed.
- The root-cause classes published with this evaluation describe general mechanisms. Once they have been fixed, a
  **fresh, separately generated set** must be used for release acceptance, because repeated aggregate feedback from
  one set can itself shape development.
