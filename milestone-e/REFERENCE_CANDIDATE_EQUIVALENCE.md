# Reference-candidate equivalence (Milestone E, R6)

**Question.** Does each of the ten compiled presets, applied as an immutable **reference candidate** through the runtime path, make the firmware hand the radio exactly what the reference firmware hands it for that preset?

**Method.** `milestone-e/tests/equivalence_evidence.py` (also the `ReferenceEquivalence` cases of `test_milestone_e.py`):
- Reference: c4 r2 (`ctl-on-c4`, image `1fa0363e…`) running preset *n*.
- Candidate: the e1 development image (`8b97eecd…`) running `ref-RXnn` (`candidates.reference_candidate(n)`) as a runtime candidate.
- Both run in emulation with the radio chip stubbed (`tests/rf_trace_emu.py`), so the compiled SGF22 RF callback runs. Every frame handed to the radio is recorded as kind, channel and **encoded** bytes, together with the callback periods.
- Two paths per preset:
  - **flight start:** `APPLY RXnn` on c4 against an APPLY of the candidate on e1, 60 callbacks;
  - **bind:** a radio bind with receiver number *n* on c4 against a computer-initiated bind (`APPLY <h> BIND 20`) of the candidate on e1, 140 callbacks. The aircraft answers after 3 beacons in both cases.
- After each run, e1's `CFG` readback is compared with the independent derivation (`candidates.derived`).

**Result: EQUIVALENT.** All 20 runs (10 presets × 2 paths) are byte-identical in frames and periods, and every readback (address, hops, digest) equals the independent derivation. Per-preset frame counts, kinds, first frames and the SHA-256 of each sequence: `milestone-e/results/reference_equivalence.json`.

| Preset | Flight frames | Bind frames (A0 / A1 / FL) | Readback digest (as candidate) |
|---|---|---|---|
| RX00 | 20 | 3 / 14 / 39 | 1F11A192 |
| RX01 | 20 | 3 / 14 / 39 | 24ED9FEE |
| RX02 | 20 | 3 / 28 / 35 | 78C1048C |
| RX03 | 20 | 3 / 28 / 16 | 7AC107B2 |
| RX04 | 20 | 5 / 28 / 14 | 7BC10945 |
| RX05 | 20 | 3 / 14 / 39 | 2BB26B84 |
| RX06 | 20 | 5 / 28 / 14 | D6DF0553 |
| RX07 | 20 | 0 / 0 / 47 (reconnect) | 18CAFAC8 |
| RX08 | 20 | 0 / 0 / 47 (reconnect) | A32A7644 |
| RX09 | 20 | 3 / 14 / 35 | 1B119B46 |

**Repeated on the rebuilt development image** `p51r2e2` (`206e1528…`) against c4 r3 (`90b2833a…`): **EQUIVALENT**, all 20 runs, with the same frame counts and digests as in the table. Evidence: `milestone-e/results/reference_equivalence_e2.json`.

**Final build** `p51r2e3` (`22e04745…`, submitted for review) against the accepted c4 r3 (`90b2833a…`): **EQUIVALENT**, all 20 runs, identical to the run on `p51r2e2`. Evidence: `milestone-e/results/reference_equivalence_e3.json`.

**Limits.**
- This is emulation: the radio chip, its timing and the aircraft are modelled. It shows the firmware hands the radio identical bytes in identical order. It does not show what the RF looks like.
