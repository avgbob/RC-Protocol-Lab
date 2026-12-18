# Deterministic Similarity Engine Specification

## 1. Core Invariants

1. **Missing evidence is NEVER a contradiction.** Any `None` or empty field in `UnknownCaptureObservation` contributes `0` to `contradiction_count` and `0` penalty; it is recorded explicitly in `missing_evidence` and generates concrete `predicted_unmeasured_characteristics`.
2. **No forced matches.** The engine outputs one of four explicit classifications:
   - `KNOWN_PROTOCOL_MATCH`: `contradiction_count == 0`, `support_ratio >= 0.85`, `support_count >= 4`.
   - `KNOWN_FAMILY_VARIANT`: `contradiction_count <= 1`, `support_ratio >= 0.55`, `support_count >= 2`.
   - `KNOWN_PHY_UNKNOWN_PROTOCOL`: No protocol matches cleanly, but an RF framing/encoding family is supported with zero contradictions.
   - `UNKNOWN_PHYSICAL_LAYER`: Observations contradict all tabulated protocols and standard framing templates; engine abstains.
3. **Independent framing/encoding ranking.** `ranked_framing_encoding_candidates` evaluates 10 RF framing families (including `PROPRIETARY_OR_RATE_MISMATCH_GFSK`) independently of specific protocol matches.
4. **Evidence-coverage damping.** Protocol ranking uses `rank_score = (score / (max_evaluated + 4.5)) - 0.15 * len(contradicting)` so multi-dimension corroboration (e.g., 6 matching dimensions) properly outranks sparse 1-feature coincidences without inventing uncalibrated Bayesian priors.

## 2. Evaluated Observation Dimensions

| Dimension | Weight | Contradiction Rule |
|---|---:|---|
| Bitrate (kbps, ±5% tolerance) | 3.0 | Contradiction only if both observed and protocol bitrates are known and disjoint |
| Modulation | 1.5 | Contradiction only if explicitly measured and mismatched |
| Frequencies (startup + operational MHz) | 2.5 | Partial overlap gives fractional support and flags unmatched frequencies as contradictions for static-table protocols (neutral for `PER_ID_DERIVED_TABLE`) |
| Operational period (µs, configurable ±% tolerance) | 2.5 | Direct match = 2.5; 2×–4× integer multiple (single-channel dwell view) = 1.0; otherwise contradiction |
| Raw prefix / alt-alignment vs static addresses (all 32 bit-shift/rev/inv views) | 3.5 | Contradiction only if protocol has static-only addresses; neutral if protocol also uses runtime `rx_tx_addr` |
| Packet / stable raw byte length | 2.0 | Checks single-frame envelope (payload + 6..12 B overhead) and back-to-back burst envelope (`consecutive_payload_writes >= 2`) |
| Explicit framing / scrambling / CRC | 2.0 ea | Evaluated only when measured |

## 3. Next Distinguishing Acquisition

`propose_next_acquisition()` deterministically selects the highest-leverage next capture (raw bitstream center + single-axis step, swept-channel spectrum/bind capture, guided single-axis sweep, or multi-bitrate / second-TX identity check) with explicit `separates` list and `estimated_cost` (`power_cycles`, `operator_actions`) directly consumable by HOPDIAG's `MinimaxSeparationPlanner`.
