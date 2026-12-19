# Evaluation report — independent receive-side acceptance

* **Evaluated:** `avgbob/RC-Protocol-Lab` `research/hopdiag-ng-irx4-beta` @ `20e68fc0ba94b8341d7b742ab75d2f61815cceeb` (read-only `git archive` export, fetched 2026-12-19)
* **Frozen predictions:** `results/PREDICTIONS.json`, SHA-256 `5def558ee45612d2efdb2a87e5f312a46f183496a024817a88a14e3bfef608d5`
* **Metrics:** `results/EVALUATION_RESULTS.json`, metrics SHA-256 `cd2c6c057bcf156ad9f331b678303813f344029f738d7dd2560949ed27c287c3`
* **Fixtures:** 12, of which 4 are recorded-data replay and 8 emulator/simulated. **No hardware validation is claimed.**

## 1. Reproducibility

Phase 1 was run twice from scratch, as two independent processes into separate directories. Both gave byte-identical `PREDICTIONS.json` (sha256 `5def558e…`). Scoring each gave byte-identical `EVALUATION_RESULTS.json` (metrics sha256 `cd2c6c05…`). An earlier official freeze (`4558b1ea…`) differed only in the evaluator's handling of a wall-clock field (`BLINDING_PROTOCOL.md` §4.2). Metric groups 1, 2, 3, 4 and 6 are identical between that freeze and this one.

## 2. Results by dimension (never combined)

| # | Dimension | Result | Gate | Pass |
|---|---|---|---|---|
| 1 | Correct identifications | **0 / 2** in-database fixtures named correctly; truth in the consistent set 0 / 2 | rate ≥ 1.00 | ✗ |
| 2 | False identifications | **1** (ACC-10 → Q303); 1 / 10 non-identifiable fixtures (95 % CI 0.003–0.445) | = 0 (hard) | ✗ |
| 3 | Abstentions | correct abstentions **9 / 10** (0.90); over-abstention **2 / 2** (1.00) | ≥ 1.00 and ≤ 0.50 | ✗ |
| 4 | Discovery completeness | pooled mean **0.447** over 6 scored fixtures and 38 parameter scores | ≥ 0.75 | ✗ |
| 5 | Evidence integrity | 78 / 84 checks pass, 2 n/a; **4** fixtures with a failure (2 provenance, 2 unevidenced findings) | all pass | ✗ |
| 6 | Instrument limitations | primary limitation correct on **9 / 12**; instrument_limited, empty_capture and corpus_gap each recognised when present | all correct | ✗ |

The gates are strict acceptance criteria declared before the run. They are reported per dimension so that, for example, the good behaviour on abstention and instrument limits stays visible next to the identification failures.

### 2.1 Identification (dimensions 1–3)

| ID | Truth | Outcome | Consistent set | Note |
|---|---|---|---|---|
| ACC-01 | out of database (real) | correct abstention | 5 | recorded-data replay |
| ACC-02 | out of database (real, corpus gap) | correct abstention | 0 | all 4 requested captures were corpus_gap |
| ACC-03 | out of database (real) | correct abstention | 15 | recorded-data replay |
| ACC-04 | Redpine look-alike | correct abstention, Redpine not named | 29 | Redpine eliminated **on bit rate** (249,940 vs 250,000), not on the CRC that actually differs |
| ACC-05 | novel 500 kbit/s | correct abstention | 9 | |
| ACC-06 | out of database (real) | correct abstention | 9 | recorded-data replay |
| ACC-07 | **ESky** | over-abstention | 0 | the bit rate stayed UNRESOLVED; the engine never left `tx_off`/`tx_on` (16 requests over 7 rates) |
| ACC-08 | 2 Mbit/s, beyond envelope | correct abstention | 0 | 6 requests refused by the instrument |
| ACC-09 | ambiguous dump | correct abstention | 8 (≥ 3 required) | |
| ACC-10 | plain nRF24 (out of database) | **FALSE IDENTIFICATION: Q303** | 1 | supports: bitrate, check, whitening |
| ACC-11 | **KF606** | over-abstention | 1 (Q303) | KF606 contradicted on **channels** |
| ACC-12 | empty air | correct abstention | 0 | empty_capture |

Root causes, with the code-level analysis in `CONFIDENCE_MATH_REVIEW.md`:

* **ACC-10 (false ID).** One framing decode (CRC16-0x1021 init 0xFFFF, no whitening) became two "structural" supports for an XN297 protocol (M1, M3). The measured packet period was 24,000 µs, the per-channel revisit time (4 × 6,000 µs). That eliminated 95 protocols, 17 of them on period alone. Q303 survived because its database entry has no period, length or channel values (M2, M4). The gap phases themselves were *not* used as evidence (dimension 5 passes for ACC-10).
* **ACC-07 (ESky missed).** In the bind phase ESky transmits on address 00 00 00. A 24-bit all-zero key is *trivial* and therefore not accepted as structure, so rate discovery never resolved. This is a discovery limit, not a naming error.
* **ACC-11 (KF606 missed).** The dump's two channels (2423/2426 MHz, derived from the TX id as in the upstream source) contradict the database's KF606 channel table, which is the fixed-ID table of the upstream file. A per-TX-id channel rule is stored as a constant. The engine also measured a period of 6,000 µs where KF606 transmits every 3,000 µs (the per-channel interval, M4).

### 2.2 Discovery completeness (dimension 4)

Scored only where the truth fixes the parameter, independent of naming:

| ID | rate | sync | frame/payload | check | channels | period | other | mean |
|---|---|---|---|---|---|---|---|---|
| ACC-04 | 1 | 0 (sync found 3 bits late: `9c8e9c88` = `d391d391` shifted into the length byte) | 0 | 0 | 0 | 0 | control 0 | 0.143 |
| ACC-05 | 1 | 1 | 0 | 0 | 0 | 0 | control 0 | 0.286 |
| ACC-07 | 0 | 0 | 0 | 0 | 0 | 0 | control 0 | 0.000 |
| ACC-09 | 1 | – | 1 | 1 (sum8) | 1 | 1 | constant bytes 1 | 1.000 |
| ACC-10 | 1 | 0 (31 of 32 bits inside the address, 1 bit into the payload) | 1 | 1 (crc16 0x1021 init 0xFFFF) | 1 | 0 (24,000 vs 6,000) | – | 0.667 |
| ACC-11 | 1 | – | 1 | – | 1 | 0 (6,000 vs 3,000) | constant bytes 1 | 0.800 |

Per parameter: rate 0.833, payload 1.0, constant bytes 1.0, channels 0.5, check 0.4, frame bytes 0.25, sync 0.25, period 0.167, control bytes 0.0. The engine is strong at rate and byte-level structure of decodable captures. It is weak at the CRC/framing step on frames whose payload varies (ACC-04 and ACC-05: "no structural family, all different after the sync"), at sync alignment, and at telling packet period from per-channel revisit time. The sync scoring rule (the reported word must lie inside preamble+sync) was fixed before the run. Both sync misses are alignment offsets, not wrong words.

### 2.3 Evidence integrity (dimension 5)

| Check | pass | fail | n/a |
|---|---|---|---|
| result hash seal valid | 12 | 0 | 0 |
| hypotheses cite the frozen result hash | 12 | 0 | 0 |
| file-name / label / alias perturbation invariant | 12 | 0 | 0 |
| no corpus_gap capture in positive evidence | 12 | 0 | 0 |
| positive findings cite completed captures only | 12 | 0 | 0 |
| positive findings carry evidence | 10 | **2** | 0 |
| provenance tag accurate | 8 | **2** | 2 |

* **Provenance (ACC-09, ACC-11).** Emulated XN297Dump text imported through `flow.import_dump` is tagged RECORDED. The importer assumes every imported file is a recording. An importer cannot know, but the result then overstates its epistemic status, and the pipeline has no way to declare it.
* **Unevidenced MEASURED findings (ACC-04, ACC-05).** `timing_structural` and `receiver_emission_structural` are labelled MEASURED with no capture reference.
* **Semantic note, not scored:** in ACC-10 the `control_fields` finding counts the three corpus_gap captures (A031–A033) as "control experiments run: 3" with `frames: 0`. A missing recording is reported as an experiment that saw no frames. It stays UNRESOLVED, so no false conclusion follows, but the wording conflates absence of data with a null result.
* The misleading names (`SGF22_KF606_ESky_Redpine_bind_ch52.txt`, misleading aliases and corpus names) changed **nothing** in any fixture.

### 2.4 Instrument limitations (dimension 6)

| Truth class | predicted primary |
|---|---|
| instrument_limited (ACC-08) | instrument_limited ✓ |
| empty_capture (ACC-12) | empty_capture ✓ |
| corpus_gap (ACC-02) | corpus_gap ✓ |
| corpus_gap (ACC-10) | **identified** ✗ (the corpus_gap flag was raised, but a protocol was named anyway) |
| data adequate (8 fixtures) | underdetermined 8, which is correct for the 6 that should abstain; ACC-07 and ACC-11 should have been identified |

No forbidden flag was raised on any fixture.

## 3. Limits of this evaluation

* 12 fixtures. The rates are existence proofs of behaviours, not population estimates.
* The air-timeline fixtures pass through an independent simulated receiver (`evaluator/acc_instrument.py`), not the IRX4 hardware or the hdng-rx firmware. Chip-stage behaviour was disabled (`_chip_stages` returns False).
* Recorded-data fixtures are replays of past bench transcripts. Their true transmitter identity is an operator file label (UNVERIFIED). They are scored only on "must not name a database protocol", which follows from the project's own position that this two-motor form is outside the pinned database.
* The two in-database emitters were implemented from the upstream source at `85810ab2` by this suite's author. A misreading of that source would bias dimension 1 against the engine. The cited functions are listed in the sealed truth for checking.
