# Deterministic Mathematical Discovery Architecture for Generalized HOPDIAG

**Scope:** Host-side, zero-LLM, zero-neural-network deterministic mathematical investigation and adaptive experiment-planning engine for generalized HOPDIAG.  
**Implementation:** Pure Python 3 standard library (`hopdiag_discovery/`), completely decoupled from the STM32/AVR HOPDIAG firmware being developed separately.  
**Hardware Status:** No hardware experiments were run, no firmware was flashed, and `main` / existing research branches were left untouched.

---

## 1. Design Principles

1. **Zero LLM / Zero Neural Network Runtime:** Every inference, hypothesis-generation, guided-capture, and experiment-selection step uses exact bounded enumeration, linear/modular arithmetic, GF(2) CRC search, prefix-tree state merging, non-parametric change-point detection (CUSUM + Pettitt), and version-space minimax / entropy separation.
2. **Zero Privileged Protocol Answers:** Known F35/SGF22 constants (`uint8(id0+id1+id2)%5`, `sum&3`, `08 02 F7`, `{12, 42, 27, 57}`) are never hardcoded in the engine. They are recovered solely from general bounded hypothesis families applied to historical or synthetic observations.
3. **Explicit Epistemic Boundaries:**
   - Every finding is labeled `HISTORICAL_REPLAY`, `SYNTHETIC_SIMULATION`, or `PROSPECTIVE_VALIDATION`.
   - When calibrated priors or likelihoods are unavailable, the default planner (`MinimaxSeparationPlanner`) uses prior-free worst-case elimination; `EntropyInfoGainPlanner` emits an explicit uncalibrated-prior warning rather than fabricating Bayesian confidence values.
   - When all hypotheses are falsified, the engine emits `MODEL_MISSPECIFICATION` with residual diagnostics rather than forcing a best-fit winner.
   - When multiple hypotheses remain observationally equivalent under all eligible experiments, the engine emits `ABSTAIN_UNRESOLVABLE`.
   - Transmitter output changes are never promoted to confirmed receiver acceptance without independent RX output/bench confirmation.

---

## 2. Package Architecture (`hopdiag_discovery/`)

| Layer | Module | Deterministic Responsibilities (21 Discovery Targets) |
|---|---|---|
| Core Data | `models.py` | Immutable `PacketRecord`, `ExperimentSpec`, `ExperimentOutcome`, `Hypothesis`, `PlannerStatus`, `SelectionExplanation` |
| RF & Framing | `rf_fingerprint.py` | (1) Bitrate, address/payload lengths, CRC pass rate, standard vs enhanced XN297/NRF24, bind vs flight channels |
| Clustering | `clustering.py` | (2) Message-type clustering by direction, length, address, constant header runs, and pairwise Hamming distance |
| Payload Fields | `fields.py` | (3, 8–13) Constant vs variable bytes, active bitmasks, bitfield spans, unsigned / two's-complement / sign-magnitude / offset-binary decoding, packed 10/11/12/16-bit LE/BE controls, scaling & inversion, trim clicks, mode flags, conditional fields |
| Identity & Addr | `identity.py` | (4–6) TX/RX identity extraction, length determination (2–5 B), bind-payload slice matching (direct/reversed), fixed prefix/suffix & CRC-appended flight address derivation |
| Integrity | `checksum.py` | (7) Bounded CRC-8 / CRC-16 recovery (poly, init, xorout, refin/refout, endianness) and modular checksums (sum8, neg_sum8, xor8 + offset) |
| Sequence & PID | `sequence.py` | (14–15) Linear mod counters, split-bit dwell/tour counters (arbitrary stride 2/4/8), and 2-bit NRF24/XN297 PID transition rules |
| Timing | `timing.py` | (16) Robust inter-packet period, IQR jitter, packets-per-dwell, tour period, RX turnaround window, CUSUM + Pettitt change-point detection |
| Frequency & Hop | `frequency.py` | (17–18) Bounded symbolic regression over `R x C` tables (affine, piecewise monotone step-offsets, ROM LUT fallback), modular byte-sum row rules (wrapped/unwrapped), cyclic rank permutations, and sum/XOR traversal selectors |
| State & Telem | `fsm.py` | (19–20) Timestamped TX+RX phase-segmented FSM inference and RX telemetry status-bit / battery-nibble correlation |
| RX Recovery | `recovery.py` | (21) Retain-one directed cycle concordance (all 6 cyclic orders of 4 channels), matched-gap frozen vs advancing blackout comparison, `T_loss` and `T_dwell` bounds |
| Guided Capture | `guided_capture.py` | All 11 operator instructions, all 10 anomaly/field detectors, repeat consistency, TX-vs-RX acceptance separation |
| Planning | `planner.py` | `ExperimentInterface`, safety/capability filter, `FixedExhaustivePlanner`, `SequentialRulePlanner`, `EntropyInfoGainPlanner`, `MinimaxSeparationPlanner`, independent confirmation scheduler |
| Validation | `f35_replay.py`, `benchmark.py`, `reconcile_freq.py`, `cli.py` | Unbiased F35 corpus replay, 7-scenario × 4-planner benchmark suite, programmatic frequency-table reconciliation, CLI entry point |

---

## 3. Summary of Frequency-Table Reconciliation (`5 + 4r` vs `12, 42, 27, 57`)

Programmatic verification (`hopdiag_discovery/reconcile_freq.py`, full report in `FREQUENCY_TABLE_RECONCILIATION.md`) confirms:
- The expression `5 + 4r + {0, 17, 36, 53}[c]` (with `+1` at `(2,1)`) produces **0 / 20 exact cell matches** against the canonical SGF22 table `{12, 42, 27, 57} .. {24, 55, 39, 71}` and is **not** any global affine or coordinate transformation of it.
- It was a **prose transcription error** in four markdown files of commit `9786c4e2` on branch `research/sgf22-unified-family-architecture`; the actual benchmark script and compiled STM32/AVR JSON measurements in that commit benchmarked the canonical `{12, 42, 27, 57}` table.
- Running our unbiased `discover_frequency_table_formulas()` on the canonical table independently recovers the exact 20/20 piecewise formula:
  `b0 = 12 + 3*r; col[0] = b0; col[1] = b0 + 30 + (r >= 2); col[2] = b0 + 15; col[3] = b0 + 45 + (r >= 1) + (r >= 2)`.

---

## 4. Recommendations for Integration with Claude's HOPDIAG Firmware Platform

1. **Strict Host/Firmware Boundary:** Keep 100% of hypothesis generation, version-space pruning, guided-capture analysis, and experiment selection on the host PC in `hopdiag_discovery`. Never put symbolic search, floating-point entropy, or scripting interpreters inside the STM32/AVR RF ISR.
2. **Adapter Implementation:** Implement a thin `HopdiagUsbInterface(ExperimentInterface)` class on the host that translates each `ExperimentSpec` (`identity_row_probe`, `retain_one_traversal`, `blackout_gap`, `guided_stick`) into HOPDIAG 3.4.1 / v4.0 USB serial commands (`set ident`, `set mode`, `start`, `watch`, `stop`) and parses structured `W`/`B`/`S` log records into `ExperimentOutcome`.
3. **Hard Safety Interlock Parity:** Keep both host-side pre-filtering (`is_experiment_safe_and_supported`) and firmware-side hard enforcement (radio throttle at minimum before `START`/`INIT`, explicit operator `YES` for motor-disconnected confirmation, throttle byte forced to `0` outside gated `INIT`, never above cap `51` / 20%).
4. **Uncertainty Propagation:** Have the USB adapter populate `ExperimentOutcome.uncertainty_set` whenever a bench block has weak-channel loss or non-significant cycle tie (e.g., F35 `R6` or `R10`), and set `valid=False` on `C_INVALID` or interrupted rounds so the planner never falsely eliminates a true hypothesis from a noisy run.
5. **Independent Confirmation Gate:** Before promoting any newly discovered protocol profile to a production MultiProtocol PR, require the planner to reach `CONFIRMED` (sole survivor + at least one held-out independent confirmation test) and require direct motor-disconnected control-surface verification rather than telemetry alone.
