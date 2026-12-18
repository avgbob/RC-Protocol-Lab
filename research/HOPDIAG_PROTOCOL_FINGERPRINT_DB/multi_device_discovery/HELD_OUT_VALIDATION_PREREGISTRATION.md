# Held-Out Validation Preregistration (`TX4` / `RX4`)

**Preregistered Prior to Any Capture Inspection:** Yes  
**Held-Out Hardware Set:** `TX4` + `RX4` (sealed and unpowered until prediction freeze commit is recorded)  
**Training / Discovery Set:** `TX1`/`RX1` (existing baseline) + `TX2`/`RX2` + `TX3`/`RX3` (Phases 1–4)

---

## 1. Anti-Leakage and Prediction Freeze Protocol

1. **Physical Isolation:** `TX4` and `RX4` remain unpowered and uncaptured during Phases 1–4. No log file containing `TX4` or `RX4` may exist on disk before Step 3 completes.
2. **Deterministic Prediction Generation:** After Phases 1–4 complete, run:
   ```bash
   python3 tools/multi_device_analyzer.py freeze-predictions \
     --manifest <phase1_4_manifest.json> \
     --held-out-tx TX4 --held-out-rx RX4 \
     --out predictions_tx4_rx4.json
   ```
3. **Cryptographic Freeze:**
   - Compute `sha256sum predictions_tx4_rx4.json`.
   - Commit `predictions_tx4_rx4.json` (and its SHA-256 entry in `SHA256SUMS.txt`) to `research/hopdiag-protocol-fingerprint-db` BEFORE running `E10_HELDOUT_TX4_RX4`.
   - The commit timestamp and hash prove predictions were frozen prior to inspecting `TX4`/`RX4`.
4. **No Retroactive Retuning:** Thresholds, timing tolerances, channel-confidence cutoffs, and OP_ID formulas in `predictions_tx4_rx4.json` may **not** be altered after `E10` is captured. Any post-hoc explanation must be labeled `POST_HOC_EXPLORATORY`, never counted as a held-out pass.

---

## 2. Frozen Prediction Schema (`predictions_tx4_rx4.json`)

Each field carries an explicit `prediction_mode`: `EXACT`, `FORMULA`, `RANGE`, or `ABSTAIN` (if Phases 1–4 had insufficient evidence for that domain).

| Domain | Frozen Prediction Type | Quantitative Pass Criterion on `TX4`/`RX4` |
|---|---|---|
| 1. `ENCODING` | `EXACT` | `>= 95.0%` zero-error CC2500 FEC+interleaver+PN9 decode on peak channel; `TX4` dual-CRC valid (`pt[0]=0x20`), `RX4` outer-CRC-only valid (`20 CA DE <RX4_ID> D3 000000000000`). |
| 2. `SPLIT_BIND` | `EXACT` | `RX4` solo classified `true_tx_continuous` on predicted RX bind channel (expected `CH51`), `CH49` negative control `zero_packet_control`; `TX4` solo classified `true_tx_continuous` on predicted TX bind channel (expected `CH50`). |
| 3. `TX_ID` / `RX_ID` | `RANGE` / `EXACT` | If training supported unique IDs: `TX4_ID not in {TX1,TX2,TX3}` and `RX4_ID not in {RX1,RX2,RX3}`. If lot-prefix rule was frozen: prefix matches. |
| 4. `OP_ID` | `FORMULA` | Applying the frozen formula (e.g., `bytewise_add_mod256`) to measured `(TX4_ID, RX4_ID)` matches measured `OP_ID(TX4,RX4)` on **all 3 bytes (24/24 bits exact)**. |
| 5. `FREQ_TABLE` & Primary | `EXACT` / `FORMULA` | If `universal`: `TX4` advertises `[52,55,77,81]` and operates `true_tx_continuous` on `CH52`. If `tx_specific`: `TX4` operates `true_tx_continuous` on its own advertised `ch_table[0]` (and matches any frozen ID-to-channel rule). |
| 6. `TIMING` | `RANGE` | All 5 timing metrics (`TX bind`, `RX beacon`, `RX superframe`, `OP slot`, `dup spacing`) fall within frozen tolerance (`+/-1.5%` oscillator band around training population median), and operational duplicate-tail rate `>= 90%`. |
| 7. `BIND_BEHAVIOR` | `EXACT` | `RX4` emits autonomous beacons solo (if frozen); `TX4+RX4` transitions cleanly from bind to operational control within 15 s. |

---

## 3. Scoring Rubric

Each of the 7 domains receives one deterministic outcome from `multi_device_analyzer.py score-held-out`:
- **`PASS`**: Quantitative criterion met with `>= 50` valid frames and clean negative control.
- **`FAIL`**: Quantitative criterion violated with `>= 50` valid frames and clean negative control (falsifies the frozen rule; triggers revision/scope re-evaluation).
- **`ABSTAIN_PREREGISTERED`**: Domain was marked `ABSTAIN` in the frozen prediction file due to insufficient training evidence (excluded from denominator, reported explicitly).
- **`ABSTAIN_CAPTURE_QUALITY`**: Held-out capture had `< 50` valid frames or contaminated negative control (requires clean re-capture of `E10`, never forced to pass or fail).

### Overall Validation Verdicts
- **`VALIDATED_GENERALIZATION`**: `0` `FAIL` outcomes and `>= 5` `PASS` outcomes across the 7 domains.
- **`PARTIAL_GENERALIZATION`**: `1-2` `FAIL` outcomes (report exact failing domains; narrow scope from `universal` to `tx_specific`/`revision_specific`).
- **`FALSIFIED_OR_REVISION`**: `>= 3` `FAIL` outcomes OR `ENCODING` failure (indicates silent hardware/firmware revision or overfitted training model).
- **`INCONCLUSIVE_ABSTAINED`**: Fewer than `5` scorable domains due to abstentions.
