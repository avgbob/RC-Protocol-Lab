# Statistical verification of the HOPDIAG-NG identification / confidence rules

Companion to `../HOPDIAG_STATISTICAL_CONFIDENCE_ASSESSMENT.md`. Python 3.8+ standard library only (uses `math.comb`).
It is deterministic: seeded `random.Random`, sorted output and no clock time. Two runs give byte-identical results.

## Reproduce

```
python3 verify_confidence_defects.py --hopdiag-dir <checkout>/hopdiag-ng --commit <sha>
```

- `--hopdiag-dir` is any `hopdiag-ng` folder (the one that contains `host/`): a git worktree, or a `git archive` export.
- `--commit` records the checkout's SHA. If you leave it out, the script reads it with `git -C <dir> rev-parse HEAD` when the folder is a git checkout.
- `--fixtures` (default `./fixtures`) and `--out-dir` (default `./results`) can be changed.

To reproduce the published result, use `research/hopdiag-ng-irx4-beta` at `a45ef7d9c6798b776b680a35e312ed5fb4d1114a`:

```
git worktree add ../beta-a45ef7d a45ef7d9c6798b776b680a35e312ed5fb4d1114a
python3 verify_confidence_defects.py --hopdiag-dir ../beta-a45ef7d/hopdiag-ng --commit a45ef7d9c6798b776b680a35e312ed5fb4d1114a
```

The expected first line is `results sha256: 585166daba538bbe501fecbdfde4b966fd9d05e2ad4debe7e1a4c0995d839a15`. The run takes about 20 s.
`results/verification_results.json` also records the SHA-256 of the inputs it read:

| file | sha256 at a45ef7d (hyp.py, flow.py, session.py identical at ab02b47) |
|---|---|
| host/hypotheses/hyp.py | 2984c539598ffbfb497ec9a1ff72e996e616235f577a6ad45f1b8837d8b28ecc |
| host/imports/flow.py | 98868abde163d01c9de8e98ba159f80b629bf05f5a6182193e0dff8c2950a170 |
| host/blindrf/session.py | 30c7a3caedd8b3e38626a7d77ac00380e67a9e8472ee5a1c5b3f6c5e3472b635 |
| host/third_party/hopdiag_fingerprints_db/protocol_fingerprints.json | 085886bca655d9c86f84b5f9fc44e5ac734f6e38affa56d63f9e85e1baa8fd69 |

## Read-only guarantee

The script imports `hyp.py`, `flow.py` and `blindrf/session.py` and sets `sys.dont_write_bytecode`. It writes nothing into the checkout.
To try the Antigravity patch variant and the threshold variants, it swaps `hyp.protocols` / `hyp._compare` in memory inside a context manager and restores them afterwards.
A self-check asserts that its re-statement of the `rank()` eligibility rule (`hyp.py` L299-L320) reproduces `rank()` exactly on every input.
A second self-check asserts that its re-statement of the interval rule in `flow.blind()` (L149-L167) gives the same result as `flow.blind()`.

## Fixtures (all provenance: emulator/simulated)

| file | what it stresses |
|---|---|
| `fixtures/01_sync_specificity.json` | suffix vs full-window sync comparison, preamble+sync, 30/32 repeated sync, 16-bit sync + chip only, short observed word, 400,000 random 32-bit syncs |
| `fixtures/02_period_multiplicity.json` | Antigravity's FX probe at two of its 10 periods, harmonic aliases (T/2, T, 2T, 3T), a 600-point log grid, jittered aperiodic dump through `flow.blind()`, random dump noise, operator-tuned dump (channels taken from a DB table) |
| `fixtures/03_dependence_saturation.json` | one hop cycle repeated 1/2/5/20x through `flow.blind()`, duplicate / out-of-order timestamps (DEF-21), payload/frame double count, RatePlanner scenarios (true rate, out-of-set alias, noise) |
| `fixtures/04_open_set.json` | leave-one-out over all 107 DB entries (full-capture and dump-tool profiles): closed set vs the same observation with the entry removed; unknown device with partial overlap; empty and coarse-only noise; twin groups |
| `fixtures/05_clamp_multiplier.json` | defines the compared variants: current, DEF-22 clamp, Antigravity's DEF-02+DEF-22 patch (exact-length sync, min(1, .), m x chance <= 0.02), recommended rule, and the planner posterior transforms (min(p, 0.95), 0.9p, temperature 2, block dependence) |

These fixtures are separate from `hopdiag-ng/host/tests/test_qa_acceptance.py` (f92af56). Only one case reproduces an Antigravity probe on purpose: `P1_fx_probe_dumptool`, kept so the result can be compared. Every other case is new.

## Outputs

- `results/verification_results.json`: every number cited in the assessment, with the hopdiag-ng commit, input hashes, fixture hashes and parameters.
- `results/verification_summary.md`: the same results as tables.

## Limits

- Every result here is emulator/simulated. None is hardware-validated, recorded-data replay or live.
- The leave-one-out observations are built from each database entry's own predictions (first listed value of each feature). This is an optimistic best case for identification, so real captures will usually carry less evidence.
- The recommended rule uses null models that have not been measured: a log-uniform null for packet periods, a hypergeometric null for scanned channels, a sync-reuse floor `f_reuse = 1e-3` and smoothed cross-entry frequencies from the database. The assessment (section 7) says how each must be measured before its guarantee applies to live RF.
