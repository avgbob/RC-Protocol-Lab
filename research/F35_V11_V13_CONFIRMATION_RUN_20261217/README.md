# F35 V11/V13 confirmation run, 17 Dec 2026 (S1.0 identity map, Stage 2, Stage 1)

Completed pre-registered campaign (pre-registration `db6193f`, `research/F35_V11_V13_RECOVERY_REANALYSIS_20261217/plan_v2/`).

**Read first:**
- `FINAL_INTERPRETATION.md`: results by evidence class, Grok cross-check, recommendation.
- `STAGE2_RESULT_SUMMARY.md` and `STAGE1_RESULT.md`.
- `CHECKPOINT_LOG.md`: operator checkpoints; checkpoint 5 is pending.
- `PREREGISTRATION_REFERENCE.md`: pre-registration and deviations.
- `FIRMWARE_CHECKSUMS.txt`.

**Contents:**

| Path | Content |
|---|---|
| `raw/hdagent_lab/raw_20261217_230707.log` | Complete HOPDIAG host log: S1.0 identity records, prelude, Stage 2 |
| `raw/hdagent_lab/journal.jsonl`, `raw/hdagent_lab/runs/*/{config,result}.json` | Lab journal and per-session run records. The per-run `lines.txt` files duplicate the raw log and are omitted |
| `bridge/` | Requests exactly as queued, and the bridge results |
| `records/S1_0_identity_map_20261217.csv` | Measured RX → identity map |
| `records/V13_SMOKE_OBSERVATIONS_v2.csv` | Stage 1 operator observations |
| `records/V13_BENCH_OBSERVATIONS_completed_20261217.csv` | The V13 bench validation template, completed (operator observations; not flight validation) |
| `derived/` | gapscan, trial table, session status, pre-registered report, exploratory analysis |
| `scripts/` | Pre-registered analysis (byte-identical to `db6193f`), unchanged host harness `f35sr_gapscan.py`, exploratory `explore_clock_penalty.py`, `run_all.sh` |

**Reproduce:** `sh scripts/run_all.sh` (Python 3, standard library). It regenerates `derived/` byte for byte; check against `SHA256SUMS.txt`.

**Limits:**
- Bench only.
- Selector 2 only for Stage 2.
- Single-channel loss not measured.
- No flight validation.
