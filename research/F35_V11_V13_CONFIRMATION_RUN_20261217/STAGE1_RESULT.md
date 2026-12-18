# Stage 1 result: production V13 functional bench checks

**When:** 17 Dec 2026, 23:29–23:41 local.

**Binary:** `F35_V13_AETR.bin`, SHA-256 `3276faf4…ab34` (production V13, commit `6a9cb5a7`).
- The file was hash-verified on the bench PC before the operator flashed it.
- The module image cannot be read back.

**Identities:** measured beforehand with HOPDIAG 3.4.1 (`records/S1_0_identity_map_20261217.csv`).

**All results are operator observations on the bench:** motors physically disconnected, no flight. They are functional bench validation, **not flight validation**, and say nothing about RF performance under interference.

| Check | RX | Identity | V13 order (V11 never sends it) | Result |
|---|---|---|---|---|
| S1.1 | 50 (n0) | 2F 00 6A | DESC 21-68-52-36 | PASS: bound; A1/A2 shown; every surface correct after the activation blip; no twitches or dropouts |
| S1.2 | 51 | 2F 00 6B | ASC 24-39-55-71 | PASS, same observations |
| S1.3 | 52 | 2F 00 6C | REV 12-57-27-42 | PASS, same observations |
| S1.4a, aircraft battery off 5 s | 52 | 2F 00 6C | REV | PASS: reconnected **without rebind**, telemetry and control back in about 1 s; activation blip required after the power cycle (expected) |
| S1.4b, radio off 5 s | 52 | 2F 00 6C | REV | PASS: link back instantly **without rebind**. **Observation:** the activation throttle blip was needed again even though only the radio lost power |

**Stage 1: 5/5 PASS.**

**Limits:**
- Bind times were not timed; every bind was reported as normal.
- CH6 AUX, trims and full throws were not separately checked (template test 7).
- The TABLE-order identities (RX 53, 54) were not run under V13.

The updated V13 validation record is `records/V13_BENCH_OBSERVATIONS_completed_20261217.csv`.

**Pre-registered consequence:** production V13 remains the module image.

**Restore checkpoint 5 (RX back to 50, rebind):** PENDING operator confirmation. See `CHECKPOINT_LOG.md`.
