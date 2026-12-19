# Blinding protocol and disjointness proof

Evaluated target: `avgbob/RC-Protocol-Lab` branch `research/hopdiag-ng-irx4-beta` at commit `20e68fc0ba94b8341d7b742ab75d2f61815cceeb` (read-only `git archive` export; no file of the evaluated tree was modified, and nothing in this package imports or patches production code except as the black box under test).

## 1. Two zones

| Zone | Path | Who may read it before the freeze |
|---|---|---|
| Blind | `fixtures/blind/` | the system under test (Phase 1) |
| Sealed | `sealed_ground_truth/GROUND_TRUTH.json` | nobody in Phase 1; only `run_score.py` (Phase 2) and the author-side `check_disjointness.py` |

The blind zone contains only opaque ids `ACC-01` … `ACC-12`, the input kind (`capture_file`, `air_timeline`, `recorded_corpus`), the declared provenance label and instrument, and SHA-256 hashes of every fixture file. It never contains a protocol name, a source recording name, an address, a sync word, a check polynomial or an expected result. The id → fixture mapping is shuffled with a fixed seed (20261219) and recorded only in the sealed zone.

## 2. Phase 1 — predict and freeze

```
python3 evaluator/run_predict.py --hopdiag-root <export>/hopdiag-ng --blind-dir fixtures/blind \
        --out results --commit 20e68fc0ba94b8341d7b742ab75d2f61815cceeb
```

* `run_predict.py` refuses to run if the blind directory lies inside `sealed_ground_truth/`, never opens the sealed zone, and verifies every fixture file against `MANIFEST.json` before use.
* It drives the unmodified pipeline: `imports/flow.import_dump` for capture files, `hdcoll.runner.Runner` in `replay` mode for the recorded corpus, and `Runner` in `sim` mode with an independent instrument (`evaluator/acc_instrument.py`, no hopdiag code) for air timelines. Each run ends in the pipeline's own `derive.finish` (hash-sealed `result.json`) and `hypothesise`.
* Each fixture is run a second time with a misleading file name / user label / session alias / corpus name that mentions in-database protocols (SGF22, KF606, ESky, Redpine). The decision content must not change.
* The output `results/PREDICTIONS.json` (sorted keys, deterministic) is frozen by `results/PREDICTIONS.sha256`. Run-specific values (collection / session ids, wall-clock times) are excluded from the normalized result hash.

## 3. Phase 2 — unseal and score

```
python3 evaluator/run_score.py --predictions results/PREDICTIONS.json
```

`run_score.py` first re-hashes PREDICTIONS.json and refuses to score if it differs from PREDICTIONS.sha256, then opens the truth and scores six separate metric groups (never collapsed into one number).

## 4. Disclosures (what happened between generation and the freeze)

1. **Dry run for instrumentation, not tuning.** One dry run was made before the official freeze to check that the harness executed end to end. It showed that the engine requests operator phases (`link_throttle_sweep`, `link_throttle_quarter`, `link_steering_half_left/right`) that the first air timelines did not contain, so every air fixture reported a spurious corpus gap. The generator was extended to record those phases for every air fixture **except** the deliberate gap fixture, and the fixtures were regenerated. No fixture parameter, expected result or scoring rule was changed in response to an identification outcome.
2. **Evaluator measurement fix after the first official freeze.** The first official freeze (PREDICTIONS sha256 `4558b1ea…`) flagged three air fixtures as *not* invariant to the misleading label. Inspection showed that every decision field was identical; only the engine's `effort.wall_s` (wall-clock seconds) differed, which the evaluator's volatile-key list had missed. `wall_s` and `running_s` were added to the volatile set and Phase 1 was re-run twice from scratch. No other change was made; the identification, discovery and limitation outcomes of the two freezes are identical.
3. **Real-recording exclusion.** `FRESH_BIND_VALIDATION.log` was not used, although none of its packets is in the tree, because a validation result derived from it exists in the evaluated tree (`host/third_party/grok_4eb1dee/validation/fresh_bind_validation_results.json`). Recordings that are indexed in the tree (`AUTO_SCAN_01`, `HOP_CHANNEL_VALIDATION.log`, `RX3_SOLO`) were not used.

## 5. Disjointness proof

`evaluator/check_disjointness.py` (output `results/DISJOINTNESS.json`, `all_disjoint: true`) scanned **1,422 files** of the evaluated tree (archives and .gz members included), **2,386 payload text lines** and **103,748 raw packet keys** (channel + bytes) found anywhere in the tree's captures, corpora and fixtures.

| Check | Statement | Result |
|---|---|---|
| D1 | no fixture file (or its gzip content) has the SHA-256 of any tree file | 0 collisions, all 12 fixtures |
| D2 | no recorded packet (channel, bytes) of a recorded-data fixture occurs in the tree | ACC-01 0/900, ACC-02 0/403, ACC-03 0/79, ACC-06 0/906 |
| D3 | no payload line of a text-capture fixture occurs in the tree | ACC-09 0/16, ACC-11 0/8 |
| D4 | no generated address / sync / TX id occurs as hex text in the tree | 0 hits for every identifier of ACC-05, -07, -08, -10, -11 |
| D4b | the two in-database targets (ESky, KF606) are never test targets of hopdiag-ng | they occur only in candidate lists of `schema/examples`, in compiled firmware protocol tables, and in the upstream census research files |
| D5 | the source recordings of the four recorded-data fixtures are absent from the tree by SHA-256 and by name | 0 hits |

The recorded-data fixtures are slices of three bench transcripts that are not indexed anywhere in the tree (source SHA-256 values are in the sealed truth). The slices were scrubbed: timestamps rebased to 2000-01-01, session (`#`) and operator-note (`M`) lines removed, `@raw` lines capped per capture. Capture content was otherwise copied byte for byte.

## 6. Provenance labels

Every fixture carries exactly one label: **recorded-data replay** (ACC-01, -02, -03, -06: real bench transcripts from a CC2652P receiver running the mpm-v2 bench firmware, replayed) or **emulator/simulated** (all others: produced by `fixtures/generator/generate_independent_fixtures.py`, standard library only, zero hopdiag imports). No result in this package is hardware validation of HOPDIAG-NG. The recorded fixtures test replay of past recordings, not live receive.
