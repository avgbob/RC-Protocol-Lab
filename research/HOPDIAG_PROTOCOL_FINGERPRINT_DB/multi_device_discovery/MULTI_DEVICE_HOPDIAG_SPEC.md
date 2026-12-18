# Multi-Device HOPDIAG Protocol Discovery Specification

**Version:** 1.0.0  
**Scope:** Protocol-agnostic multi-device passive discovery workflow for HOPDIAG / HOPDIAG-NG  
**Reference Instantiation:** Two-motor differential-thrust CC2500-FEC toy aircraft (`TX1-TX4`, `RX1-RX4`)

---

## 1. Design Principle: Population-Level Protocol Recovery

Single-device capture (`N = 1`) cannot distinguish whether an observed constant (channel number, ID byte, timing period, CRC presence, or header flag) is a **universal protocol law**, a **per-transmitter constant**, a **per-receiver constant**, a **pairing-derived state**, or a **hardware/firmware revision artifact**.

This specification defines a reusable, deterministic, AI-free multi-device workflow inside HOPDIAG that:
1. Tracks physical devices and pairing histories across sessions.
2. Extracts role-separated (TX vs RX) PHY, identity, frequency, timing, and state-transition features.
3. Generates competing scope and derivation hypotheses automatically.
4. Selects the next highest-information passive acquisition via Expected Information Gain (EIG per minute).
5. Freezes cryptographic predictions for held-out unseen devices and scores out-of-sample generalization.
6. Emits `INSUFFICIENT_EVIDENCE` rather than forcing conclusions.

---

## 2. Core Data Schemas

### 2.1 Physical Device Registry (`device_registry.json`)
Assigns immutable physical labels independent of decoded RF IDs (preventing confusion if two units share a hardcoded ID or rotate dynamic IDs):

```json
{
  "schema_version": "1.0.0",
  "protocol_family": "unknown_or_candidate_name",
  "devices": [
    {
      "device_label": "TX2",
      "role": "transmitter",
      "split": "discovery",
      "lot_tag": "workshop_batch_a",
      "physical_notes": "stock shell, tape-labeled TX2",
      "observed_rf_ids": [],
      "revision_flag": "unverified"
    },
    {
      "device_label": "RX4",
      "role": "receiver",
      "split": "held_out",
      "lot_tag": "workshop_batch_a",
      "physical_notes": "props removed; sealed until prediction freeze",
      "observed_rf_ids": [],
      "revision_flag": "unverified"
    }
  ]
}
```

### 2.2 Capture & Pairing History Manifest (`capture_manifest.json`)
Associates every passive RF log with exact active devices, prior pairing history, capture geometry, and cryptographic log integrity:

```json
{
  "schema_version": "1.0.0",
  "instrument": {
    "hardware": "Sonoff_CC2652P",
    "firmware": "mpmv2_bench",
    "mode": "receive_only",
    "preset": "nrf250k",
    "sync_cmd": "cfcfcfcf",
    "rxraw_cmd": "rxraw 40 75"
  },
  "captures": [
    {
      "capture_id": "E9_CROSSPAIR_TX2_RX3_CH52",
      "experiment_id": "E9_CROSSPAIR_TX2_RX3",
      "phase": "Phase4_CrossPair",
      "utc_started": "2026-12-18T19:10:00Z",
      "active_tx": "TX2",
      "active_rx": "RX3",
      "pairing_context": "cross_pair_fresh",
      "prior_tx_partner": "RX2",
      "prior_rx_partner": "TX3",
      "channel": 52,
      "is_negative_control": false,
      "duration_s": 20,
      "geometry_tag": "bench_jig_30cm_fixed",
      "propellers_removed_confirmed": true,
      "log_path": "Phase4_CrossPair/E9_CROSSPAIR_TX2_RX3_CH52.log",
      "log_sha256": "<64-hex-sha256>"
    }
  ]
}
```

---

## 3. Generalized Multi-Metric Channel Confidence Engine

To avoid mistaking off-channel selectivity bleed-through for true transmission (without hardcoding any site-specific interference period such as `102.4 ms`):

1. **Role Separation:** Partition decoded frames into `TX_ORIGIN` and `RX_ORIGIN` before computing any metric.
2. **Relative RSSI (`Delta RSSI`):** Within each fixed-geometry sweep of the same active emitter, compute `delta_rssi_db = median_rssi(ch) - max_ch(median_rssi)`.
3. **Decode Integrity:** Compute `zero_err_pct = 100 * (valid_viterbi_0 / valid_outer_crc)`.
4. **Negative-Control Validation:** Require `>= 1` negative-control channel per sweep; if the negative control registers `delta_rssi_db > -15 dB` or continuous valid traffic, flag the sweep `NEGATIVE_CONTROL_CONTAMINATED`.
5. **Generalized Spectral Periodicity Scan (Rayleigh Periodogram):**
   - For packet arrival timestamps `{t_k}`, evaluate Rayleigh resultant length `R_pkt(T) = |(1/N) sum_k exp(2*pi*i*t_k / T)|` across a broad period grid `T in [20 ms, 500 ms]` (coarse + fine peak refinement).
   - Record `R_max = max_T R_pkt(T)` and `T_peak`.
6. **Superframe vs Environmental Gating Separation:**
   - Compute inter-packet intervals `dt_k = t_{k+1} - t_k`, short-slot median `dt_short`, and silent gaps `dt_k > 2.5 * dt_short`.
   - A genuine device superframe (e.g., RX `~109.7 ms` with `~38.8 ms` listen gap) exhibits **high RSSI** (`delta_rssi_db >= -8 dB`), **high zero-error rate** (`>= 95%`), **low packet-arrival `R_max <= 0.30`**, and **high gap-onset `R_gap >= 0.85`**.
   - Environmental gated bleed-through exhibits **weak RSSI** (`delta_rssi_db <= -15 dB`) and/or **high packet-arrival `R_max >= 0.65`** with degraded zero-error rate.

---

## 4. Cross-Device Feature Comparison & Scope Classification

For any extracted protocol feature `F` (byte field, channel number, channel table, timing period, CRC rule) observed across `N_tx >= 3` transmitters, `N_rx >= 3` receivers, and `N_pair >= 3` pairings (including `>= 1` cross-pair):

| Scope Class | Deterministic Recognition Rule |
|---|---|
| `universal` | Identical across all `>= 3` TXs, `>= 3` RXs, and all pairings (for timing: within `+/-1.5%` oscillator band and proportional scaling). |
| `tx_specific` | Constant across restarts and across different RX partners for a given TX, but differs across distinct TXs. |
| `rx_specific` | Constant across power cycles and across different TX partners for a given RX, but differs across distinct RXs. |
| `pairing_specific` | Changes when a TX pairs with a different RX AND when an RX pairs with a different TX; deterministic on repeated binds of the same pair. |
| `session_dynamic` | Changes across restarts or repeated binds of the exact same `(TX, RX)` pair. |
| `revision_specific` | Discrete structural break (PHY/CRC failure, header change, `> 2%` non-proportional timing shift) isolated to a subset of physical units. |
| `INSUFFICIENT_EVIDENCE` | Fewer than 3 units/pairs observed, negative-control failure, or unresolved ambiguity. |

---

## 5. Automatic Competing Hypothesis Generation & EIG Acquisition Selector

### 5.1 Automatic Hypothesis Generator
Given a `N = 1` seed capture (one TX, one RX, one operational link), HOPDIAG automatically instantiates:
1. **Scope Hypotheses** for every constant field (ID, channel table, bind channel, timing period): `{universal, tx_specific, rx_specific, pairing_specific, session_dynamic, revision_specific}`.
2. **Derivation Formula Bank** for any multi-byte operational ID `OP` given `(TX, RX)`:
   - `bytewise_add_mod256`: `(tx[i] + rx[i]) & 0xFF`
   - `carry24_be_add`: `(TX24_BE + RX24_BE) & 0xFFFFFF`
   - `carry24_le_add`: `(TX24_LE + RX24_LE) & 0xFFFFFF`
   - `bytewise_xor`: `tx[i] ^ rx[i]`
   - `bytewise_sub_tx_rx`: `(tx[i] - rx[i]) & 0xFF`
   - `tx_only_constant_offset`: `(tx[i] + c[i]) & 0xFF`
   - `rx_only_constant_offset`: `(rx[i] + c[i]) & 0xFF`
   - `nonlinear_deterministic_unknown` / `session_random`
   Formulas already falsified on the seed pair receive near-zero prior; surviving formulas are retained for multi-device discrimination.

### 5.2 Deterministic Next-Acquisition Selector
At each step, HOPDIAG computes the expected Shannon entropy reduction per bench minute for each feasible unexecuted passive experiment `E`:
```text
EIG(E) = sum_{d in domains(E)} [ H(P_d) - sum_{o in outcomes(E,d)} P(o) * H(P_d | o) ]
score(E) = EIG(E) / estimated_bench_time_min(E)
```
HOPDIAG selects `argmax_E score(E)` subject to prerequisite constraints and stops when all stopping rules in `ADAPTIVE_EXPERIMENT_DECISION_TREE.md` are satisfied or when `max_E EIG(E) < 0.15 bits`.

---

## 6. Held-Out Prediction Freeze, Scoring, and Abstention

1. **Split Enforcement:** Any device labeled `"split": "held_out"` in `device_registry.json` is excluded from feature aggregation and hypothesis updates until a valid `frozen_predictions.json` exists.
2. **Cryptographic Freeze:** `freeze-predictions` serializes all surviving rules with canonical JSON, embeds the training manifest SHA-256 and its own content SHA-256, and refuses to overwrite an existing freeze file.
3. **Blind Scoring:** `score-held-out` verifies the freeze SHA-256, decodes held-out captures, scores every domain as `PASS`, `FAIL`, `ABSTAIN_PREREGISTERED`, or `ABSTAIN_CAPTURE_QUALITY`, and emits an overall verdict without ever modifying the frozen file.
4. **First-Class Abstention:** Every CLI report and JSON output includes an explicit `abstentions` array explaining exactly what evidence is missing and which single capture (if any) would resolve it.
