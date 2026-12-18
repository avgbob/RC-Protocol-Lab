# Minimum Adaptive Capture Sequence (`TX1-TX4` / `RX1-RX4`)

This sequence minimizes power cycles, hardware swaps, and bench time by reusing the validated `TX1`/`RX1` baseline, extracting maximum information from solo captures before pairing, using a single high-leverage cross-pair (`TX2 x RX3`), and reserving `TX4`/`RX4` as a strictly held-out validation set.

**All captures use:** `preset nrf250k`, `sync cfcfcfcf`, `rxraw 40 75`, receive-only, propellers physically removed, fixed bench geometry (~30 cm separation).

---

## Baseline Reused (No New Bench Time Required)
- **`TX1` (`22E456`) + `RX1` (`63E1E7`)**: Already characterized across 41 labeled channel-confidence observations (`channel_confidence_corpus.json`), `FRESH_BIND_VALIDATION_ANALYSIS.md`, and `CH51_AIRCRAFT_BIND_SWEEP_ANALYSIS.md`.

---

## Tier 1 — Essential Core Sequence (10 Captures, ~28 min Total Bench Time)

### Setup & Safety (~6.0 min)
1. Confirm **all propellers are physically removed** from `RX2`, `RX3`, and `RX4`.
2. Tape-label `TX1-TX4` and `RX1-RX4`. Keep `TX4`/`RX4` sealed in a separate bag until Phase 5.
3. Tape-mark the Sonoff CC2652P dongle position and the DUT pad (~30 cm away) on the bench.
4. Verify serial port with `python mpm_bench_capture.py ports`.

### Phase 1 — Solo Receiver Beacons (`TXs OFF`, ~4.0 min)
| Step | Experiment ID | Active DUT | Channel Sweep (Duration) | Purpose |
|---:|---|---|---|---|
| 1 | `E1_RX2_SOLO` | `RX2` only | `CH51 (15s)`, `CH50 (10s)`, `CH49 (8s, neg ctrl)`, `CH52 (10s)` | Extract `RX2_ID`, verify `CH51` true TX vs `CH50`/`CH52` bleed-through, `6386 us` + `109.7 ms` superframe, outer CRC only |
| 2 | `E2_RX3_SOLO` | `RX3` only | `CH51 (15s)`, `CH50 (10s)`, `CH49 (8s, neg ctrl)` | Extract `RX3_ID`, expand to `N=3` for lot patterns, confirm `CH51` & encoding |
| 3 | `E3_RX2_POWERCYCLE` | `RX2` (power-cycled) | `CH51 (10s)` | Confirm `RX2_ID` stability across power cycles and autonomous beacon persistence |

*Check Gate 1 (offline, 15 s):* Run `multi_device_analyzer.py analyze`. If `RX2` or `RX3` fails `true_tx_continuous` on `CH51`, run conditional `C1_WIDE_BIND_SCAN` before Phase 2.

### Phase 2 — Solo Transmitter Bind & Restart Stability (`RXs OFF`, ~4.0 min)
| Step | Experiment ID | Active DUT | Channel Sweep (Duration) | Purpose |
|---:|---|---|---|---|
| 4 | `E4_TX2_SOLO` | `TX2` only (neutral sticks) | `CH50 (15s)`, `CH49 (8s, neg ctrl)`, `CH52 (10s)` | Extract `TX2_ID`, advertised 4-channel table `pt[5..8]`, `EDEDED` vs retained `RX_ID` boot state, `5359 us` period, dual CRC |
| 5 | `E5_TX3_SOLO` | `TX3` only (neutral sticks) | `CH50 (15s)`, `CH49 (8s, neg ctrl)` | Extract `TX3_ID`, advertised 4-channel table, `N=3` lot/ID-to-channel correlation |
| 6 | `E6_TX2_RESTART` | `TX2` (power-cycled) | `CH50 (10s)` | Confirm `TX2_ID` and advertised table stability across restarts |

*Check Gate 2 (offline, 15 s):* Note each TX's advertised `ch0 = pt[5]` and `ch1 = pt[6]` for Phase 3. If `TX2` or `TX3` fails `true_tx_continuous` on `CH50`, run conditional `C1_WIDE_BIND_SCAN`.

### Phase 3 — Factory-Pair Link Establishment & Operational Verification (~5.0 min)
| Step | Experiment ID | Active DUT | Channel Sweep (Duration) | Purpose |
|---:|---|---|---|---|
| 7 | `E7_PAIR_TX2_RX2` | `RX2` on, then `TX2` on | `CH50 (15s)`, `CH_op0(TX2) (20s)`, `CH49 (8s, neg ctrl)`, `CH_op1(TX2) (10s)` | Observe `TX2+RX2` bind transition, `OP_ID(TX2,RX2)`, primary operational channel, `~5003 us` + `1312 us` dup pair, test whether `ch1` is true TX or bleed-through |
| 8 | `E8_PAIR_TX3_RX3` | `RX3` on, then `TX3` on | `CH50 (15s)`, `CH_op0(TX3) (20s)`, `CH49 (8s, neg ctrl)` | Observe `TX3+RX3` bind transition, `OP_ID(TX3,RX3)`, primary operational channel & timing |

### Phase 4 — Minimal High-Information Cross-Pairing (~3.5 min)
| Step | Experiment ID | Active DUT | Channel Sweep (Duration) | Purpose |
|---:|---|---|---|---|
| 9 | `E9_CROSSPAIR_TX2_RX3` | `RX3` on (TX3 OFF), then `TX2` on | `CH50 (15s)`, `CH_op0(TX2) (20s)`, `CH49 (8s, neg ctrl)` | Decisively separate `OP_ID` formulas (`BYTEWISE_ADD` vs `TX_ONLY` vs `RX_ONLY` vs `HASH`), test `FREQ_TABLE` dependence on RX/pairing, verify normal stock cross-pairing |

*Check Gate 3 (offline, ~2 min):* Run `multi_device_analyzer.py recommend`. Only execute conditional branch `C2`, `C3`, or `C4` if explicitly triggered by the deterministic decision tree.

---

## Mandatory Prediction Freeze Gate (Offline, ~3 min, BEFORE Opening `TX4`/`RX4`)
1. Run `multi_device_analyzer.py freeze-predictions --manifest ... --out predictions_tx4_rx4.json`.
2. Record SHA-256 of `predictions_tx4_rx4.json` in git and commit BEFORE powering on `TX4` or `RX4`.

---

## Phase 5 — Strictly Held-Out Validation (`TX4` + `RX4`, ~4.0 min)
| Step | Experiment ID | Active DUT | Channel Sweep (Duration) | Purpose |
|---:|---|---|---|---|
| 10a | `E10_HELDOUT_RX4_SOLO` | `RX4` only | `CH51 (12s)`, `CH49 (6s)` | Blind test of `RX_ID`, `CH51` split bind, superframe, outer CRC |
| 10b | `E10_HELDOUT_TX4_SOLO` | `TX4` only | `CH50 (12s)` | Blind test of `TX_ID`, advertised table, `CH50` bind, dual CRC |
| 10c | `E10_HELDOUT_PAIR_TX4_RX4` | `RX4` then `TX4` | `CH50 (12s)`, `CH_pred (20s)`, `CH49 (6s)` | Blind test of frozen `OP_ID`, primary channel, operational timing, encoding |

---

## Conditional & Optional Captures (Not Run Unless Needed)

| ID | Tier | Trigger Condition | Channels & Duration | Bench Time |
|---|---|---|---|---:|
| `C1_WIDE_BIND_SCAN` | Conditional | Any solo TX/RX fails `true_tx_continuous` on `CH50`/`CH51` | `CH45..CH56` (8 s each) | 4.0 min |
| `C2_REBIND_REPEAT` | Conditional | `E9` `OP_ID` fails bytewise addition | `TX2+RX3` fresh re-bind `CH50 (15s)`, `CH_op0 (15s)` | 2.5 min |
| `C3_SECOND_CROSSPAIR_TX3_RX2` | Conditional | Degenerate carry bytes in `E7/E8/E9` or identical tables needing reciprocal check | `TX3+RX2` `CH50 (15s)`, `CH_op0 (20s)`, `CH49 (8s)` | 3.0 min |
| `C4_RETAINED_PAIR_STARTUP` | Conditional | `E6` or `E7` boots straight to operational without bind | Paired `TX2` solo `CH50/CH_op0 (25s)`, paired `RX2` solo `CH51 (25s)` | 3.0 min |
| `O1_ROUTER_ON_OFF_ON` | Optional | Separate interference-control session | `CH52,55,63,77,81,40,52` x3 states | 7.0 min |
| `O2_EXTENDED_OSC_DRIFT` | Optional | Long-term crystal/RC ppm characterization | `TX1,TX2,TX3` `CH_op0 (60s each)` | 6.0 min |
