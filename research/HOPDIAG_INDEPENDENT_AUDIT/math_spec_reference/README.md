# HOPDIAG-NG RX mathematical specification: reference implementation and tests

This is the reference code for [`../HOPDIAG_RX_MATHEMATICAL_SPEC_FOR_CLAUDE.md`](../HOPDIAG_RX_MATHEMATICAL_SPEC_FOR_CLAUDE.md).
It needs Python 3.8 or later and uses only the standard library. Every result is **emulator/simulated**. The
records and frames are synthetic, and the Set 1 failure modes are rebuilt synthetically from their published
parameters. No fixture file is read and no hardware was used.

| file | spec area | contents |
|---|---|---|
| `period_inference.py` | 1 | Raw de-duplication, the 32-bit wrap guard with run splitting, and dt = 0 de-duplication. Also the significance-gated approximate-GCD lattice estimator, the revisit factor L (T_obs = L * T_pkt), and harmonic-aware period compatibility with a null coverage p0. |
| `hierarchical_open_set.py` | 2, 3 | Exact check identities (with emulated nRF24 / XN297 frames and the ported XN297 xorout) and the Stage-1 family gate. Stage 2 scores against the open-set H_0 in bans, using block aggregation, preamble/repeat-aware sync, rate tolerance, channel-table classes and TX-ID derivation predicates. Also the decision rule (tau0, margin, NAMED / TIE_GROUP / ABSTAIN), Wilson / Clopper-Pearson / ECE, and the monotone-transform lemma. |
| `eig_planner.py` | 4 | The EIG / cost experiment selector, with capability and corpus gates, anti-repeat blocking, and stopping rules. |
| `epistemic_state.py` | 5 | The orthogonal measurement / instrument / corpus axes, provenance, the importer default, and the invariant validator (codes E0 to E9). |
| `test_math_spec_reference.py` | 1 to 5 | 42 deterministic `unittest` cases. |
| `run_reference_tests.py` | - | Runs the suite twice and writes `results/reference_test_results.json` with per-run SHA-256 values. |
| `build_db_extract.py` | - | Rebuilds `data/fingerprint_predictions_85810ab2.json` from the bundled 107-protocol database. |
| `data/fingerprint_predictions_85810ab2.json` | - | CONFIRMED_CONSTANT predictions, families and channel-table classes for 107 protocols (upstream `pascallanger/DIY-Multiprotocol-TX-Module` @ `85810ab2`, source DB SHA-256 recorded inside). |

## Commands

Run these from the `HOPDIAG_INDEPENDENT_AUDIT` directory:

```sh
python3 -m unittest discover -s math_spec_reference -v      # 42 tests
python3 math_spec_reference/run_reference_tests.py           # twice, writes results/reference_test_results.json
```

To rebuild the DB extract, run this from a checkout of `research/hopdiag-ng-irx4-beta` (it writes into `math_spec_reference/data/`):

```sh
python3 math_spec_reference/build_db_extract.py <repo>/hopdiag-ng/host/third_party/hopdiag_fingerprints_db/protocol_fingerprints.json
```

The bundled extract comes from the database at `6913c56`, which has SHA-256
`085886bca655d9c86f84b5f9fc44e5ac734f6e38affa56d63f9e85e1baa8fd69`.

## Recorded result

`results/reference_test_results.json` records 42/42 PASS, and both in-process runs gave identical digests.
The file also holds the numeric reference vectors: the lattice estimate, the rebuilt ACC-10 L-set, FX period coverage,
HoTT evidence, leave-one-out counts, the operating curve, the finite-sample bounds and the EIG worked example. These
numbers are **reference values for porting**. They are not acceptance results for hopdiag-ng and not probability claims.
