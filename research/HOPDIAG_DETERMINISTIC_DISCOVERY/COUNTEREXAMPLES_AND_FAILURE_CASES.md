# Counterexamples and Failure Cases

This document records the explicit adversarial cases and failure boundaries tested against `hopdiag_discovery/` to ensure the engine never fabricates answers when assumptions fail.

---

## 1. Model Misspecification (`S5_Adv_Model_Misspecification`)
- **Setup:** True hop-row rule is weighted `(2*id[0] + id[1] + id[2]) & 0xFF % 5`, which lies outside the Tier-1 unweighted byte-sum hypothesis space.
- **Failure avoided:** A naive best-fit solver would pick the closest unweighted-sum hypothesis and report a false rule.
- **Engine behavior:** All 11 Tier-1 hypotheses are falsified after 2 captures -> emits `MODEL_MISSPECIFICATION` with `surviving_hypotheses = []` and diagnostic mismatch counts (`closest_hypotheses_by_mismatches`), prompting expansion to Tier-2 weighted/XOR grammars.

## 2. Unobservable Identity Byte (`S6_Adv_Ambiguous_Unobservable_ID1`)
- **Setup:** Only TX IDs with `id[1] == 0x00` are available (mirroring the historical pre-EXP2 state of stock TX1 `08 00 92` and TX2 `08 00 B1`).
- **Failure avoided:** Guessing whether `id[1]` participates in the row sum without data.
- **Engine behavior:** Eliminates all non-matching subsets in 2 captures, then stops with `ABSTAIN_UNRESOLVABLE` leaving both `row_w8_02_m5_o0` and `row_w8_012_m5_o0` alive.

## 3. Correlated Residue-Class Captures (`S7_Adv_Correlated_Sel3_Only`)
- **Setup:** All candidate IDs fall into `sum % 4 == 3` (mirroring retrospective non-F35 SGF22 captures T28, J20, CX-10).
- **Failure avoided:** Treating repeated `sel = 3` captures as proof of `sel ∈ {0, 1, 2}`.
- **Engine behavior:** Adaptive planners detect zero separating power before running a single experiment and emit `ABSTAIN_UNRESOLVABLE` at **0 captures / 0 s**.

## 4. Noisy Outcomes & Dropped Frames (`S4_Adv_Noisy_And_Dropped`)
- **Setup:** `probe_08_01_92` returns `valid=False` (corrupted/dropped capture), while `probe_08_02_F7` and `probe_10_01_F0` return ambiguous 2-row `uncertainty_set` intervals.
- **Engine behavior:** Invalid outcomes leave the version space untouched; uncertain outcomes retain all compatible hypotheses; `MinimaxSeparationPlanner` automatically routes to clean separating probes and reaches `CONFIRMED` in 4 captures with 0 errors.

## 5. TX-Only Stick Sweep Without RX Confirmation (`test_guided_capture_detectors_and_rx_distinction`)
- **Setup:** Clean aileron stick sweep with stable endpoints, tiny extraneous rudder jitter, active sequence counter on byte 0, and derived sum8 checksum on byte 6, but no direct RX servo observation.
- **Engine behavior:** Correctly isolates byte 4 as primary, flags byte 2 as extraneous, excludes byte 0 (counter) and byte 6 (derived checksum), and outputs `TX_FIELD_MAPPED_RX_UNCONFIRMED`—refusing to claim confirmed RX acceptance.

## 6. Unsafe or Unsupported Experiment Requests (`test_safety_and_capability_filter`)
- **Setup:** Candidate pool includes a `flight_test` experiment and an experiment requiring `spi_sniffer` when only `controlled_tx_emulation` is connected.
- **Engine behavior:** `is_experiment_safe_and_supported()` hard-rejects both before ranking.
