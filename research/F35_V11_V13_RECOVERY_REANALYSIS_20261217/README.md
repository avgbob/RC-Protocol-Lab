# V11 vs V13 recovery: slot-level re-analysis of the original bench data (17 Dec 2026)

This is an independent re-analysis of the V13 retain-one recovery disadvantage that Grok's audit reported. That audit is on branch `research/v11-v13-rf-performance-audit-20261217` at commit `ad909980`.

It uses only data that already existed:
- the raw HOPDIAG USB logs;
- the 3.4.1 E2 table;
- the calibration packages;
- the bench PC's V13 folder.

No firmware was built, nothing was flashed, and no experiment was run or queued.

## Read first

1. `FINDINGS.md`: the decision (questions 1–7), the receiver timing model, and the reconciliation with Grok's audit and with earlier conclusions.
2. `EVIDENCE_MATRIX.md` / `.csv`: each claim with its status (Measured / Derived / Descriptive / Untested), n and limitation.
3. `output/summary.txt`: every number, as printed by `scripts/analyze.py`.
4. `OPTIONAL_CONFIRMATION_EXPERIMENT.md`: the one remaining bench check. It is not needed for the decision.

## Layout

| Path | Content |
|---|---|
| `scripts/parse_ro.py` | Rebuilds every retain-one cut slot by slot from the raw `W` records (checksums verified): anchor, kept channel, receiver step, TX position, last anchor packet, and every kept-channel opportunity with its outcome |
| `scripts/natural.py` | Spontaneous anchor migrations and anchor reply-gap histograms from all normal four-channel tours in every raw log |
| `scripts/rxmodel.py`, `scripts/predict.py` | Receiver timing model and its predictions (anchor-only loss, broadband blackout, all six cyclic orders) |
| `scripts/analyze.py` | All tables and statistics in `FINDINGS.md` |
| `scripts/run_all.sh` | End-to-end rebuild from the committed raw tarball in `../F35_SGF22_FINAL_20261217/raw/` |
| `derived/` | The rebuilt trial table (600 cuts), the spontaneous migrations (313) and the gap histogram |
| `output/` | Analysis outputs |
| `bench_pc_records/V13_BENCH_OBSERVATIONS.csv` | The V13 bench observation sheet from the bench PC (`f35bridge/F35_V13/`). It is an unfilled template, never committed before |

## Reproduce

Requires Python 3 (standard library only).

```
sh scripts/run_all.sh     # extracts the raw logs to a temporary folder, rebuilds derived/ and output/ next to the originals
```

Then compare `derived_rebuilt/` and `output_rebuilt/` with `derived/` and `output/`. They were verified identical before commit.

## Data sources

| Source | Raw records |
|---|---|
| HOPDIAG 3.3 multi-order campaign | `raw_20261217_123617.log` in the raw tarball |
| HOPDIAG 3.4 retain-one, IDENT3 and probes | `raw_20261217_144341.log` |
| Spontaneous events | all ten raw HOPDIAG logs (3.2, 3.3, 3.4, 3.4.1) |
| E2 | `../F35_SGF22_FINAL_20261217/records/results_341/E2_interruptions.csv`. The 3.4 EXP4 frozen-gap trials are excluded as before (TX-timeout defect) |
