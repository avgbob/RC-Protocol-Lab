# 03 — Prospective Predictions and Blind Validation Record

This document provides the complete chronological audit trail of preregistered hypotheses, transparent attribution corrections, cryptographic prediction freezes, blind scoring outcomes, and pending prospective predictions.

---

## 1. Chronological Validation Ledger

| Stage | Commit SHA | Action | Outcome & Epistemic Impact |
|---|---|---|---|
| **Baseline Implementation Audit** | `b802bcb6` | Verified PHY, coding pipeline, dual CRC, and 8 real-log byte-exact vectors on Unit 1 (`TX1=22E456`, `RX1=63E1E7`, `OP_ID=85C53D`). | Established `implementation_test_vectors.json` (SHA-256 `f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d`, preserved untouched). |
| **Original Preregistration** | `10865f63` | Preregistered 31 competing hypotheses across 8 protocol domains (`11.3148 bits` prior entropy), EIG decision tree, and held-out `TX4`/`RX4` protocol. | Locked prior probabilities before multi-device testing. |
| **Amendment 1 (`TX2` Discovery)** | `18c36f53` | Analyzed `rxtxbeacon.zip` (`7,490` raw / `7,242` valid frames). Discovered `TX2 = 43446B` with hop table `[51,54,76,80]` (falsifying universal hop table). | **Transparently corrected in Amendment 2:** Amendment 1 initially attributed the observed `63E1E7` CH51 beacon to `RX2` because `TX2` advertised `63E1E7` in its paired field without a solo RX isolation capture. |
| **Amendment 2 (RX Isolation & Checksum Discovery)** | `530e5a1f` | Controlled solo powered-isolation capture `RX_ID_ISOLATION_20261218-150504.zip` (`7,775/7,775` valid; powered-off baseline `0` packets). | **Corrected attribution:** `rxtxbeacon.zip` contained `TX2` alongside `RX1 (63E1E7)`. Isolated `RX2 (Aircraft B) = 7825AB` (`pt[6]=0xF0`, `CCITT=0x7C25`). Established HOPDIAG invariant: *never infer physical device identity from another device's advertised pairing field*. Discovered & froze `pt[6] = sum(pt[1:6]) & 0xFF` prediction for `RX3`. |
| **Amendment 3 (`TX3` Verification & Cryptographic `RX3` Freeze)** | `4f392f92` | Analyzed `hdng-passive/1` archive (`A010`, `A017`, `A022`, `A023`). Verified `TX3 = 1AFD28` (`[52,55,77,81]`) and `TX3+RX3 OP_ID = 17B179`. | **Cryptographically froze `RX3` prediction bundle** prior to inspecting `RX3` solo: `SHA-256 = 9902f33b593209fa49bfba7d228eb579fc31300d9b8c94597cb52c5d677bf0a1`. Entropy reduced to `4.5021 bits`. |
| **Amendment 4 (`E2_RX3_SOLO` Blind Scoring)** | `ff96ed7f` | Blind-scored solo CH51 `RX3` log (`50,588` bytes, SHA-256 `f7dfb3f3...`) against frozen bundle `9902f33b...`. | **6 / 6 PRIMARY CRITERIA PASS** (`322/323` valid, `321/321` exact 240-bit air frames, `p ≈ 2.33 × 10^-10`). Entropy collapsed to `2.3782 bits` (`79.0%` resolved; `12/31` hypotheses falsified). |

---

## 2. Detailed Blind Scorecard — `E2_RX3_SOLO` (`MEASURED` / `DERIVED`)

Frozen in commit `4f392f92` (`SHA-256: 9902f33b593209fa49bfba7d228eb579fc31300d9b8c94597cb52c5d677bf0a1`) and scored blind in commit `ff96ed7f`:

| Criterion | Frozen Prediction (`bytewise_add_mod256`) | Blind Observation (`E2_RX3_SOLO`) | Result |
|---|---|---|---|
| `RX3_ID` (24-bit) | `FD B4 51` | `FD B4 51` (`322/322` valid frames) | **PASS** |
| `pt[6]` Checksum | `0xAA` | `0xAA` (`322/322`) | **PASS** |
| Independent `sum(pt[1:6]) & 0xFF` | `0xAA` | `0xAA` | **PASS** |
| Outer `CRC-16/CCITT` | `0x9826` | `0x9826` (`322/322`) | **PASS** |
| Full 15-Byte Plaintext | `20CADEFDB451AA0000000000009826` | `20CADEFDB451AA0000000000009826` | **PASS** |
| Full 30-Byte E7-Aligned Coded Frame (240 bits) | `99C71625A188AD4C4D432B27069162502ABEB41BB6B05DF1E69A3C839A4F` | Exact 240/240-bit match on `321/321` zero-error frames (+ 1 Viterbi-recovered frame) | **PASS** |

- **Negative-Control Pre-Power-On Baseline (`MEASURED`):** `11.543 s` quiet window with `0` packets prior to `RX3` power-on.
- **Falsified Alternatives (`DERIVED`):** `carry24_big_endian` (`FCB451`), `carry24_little_endian` (`FDB350`), `bytewise_xor` (`0D4C51`), and `rx_only_identity` (`17B179`) all scored **FAIL** on every criterion.

---

## 3. Pending Frozen Prospective Predictions (`UNRESOLVED` — Ready for Future Bench Scoring)

### 3.1 `E6_TX2_RESTART` (Next Recommended Experiment: `EIG = 1.2259 bits`, `1.2259 bits/min`)
- **Procedure:** Power-cycle `TX2` (`43 44 6B`) solo on CH50 with all aircraft OFF (preceded by powered-off baseline).
- **Discriminates:**
  - `TX_ID` persistence (`H_TXID_UNIQUE_STABLE` vs `H_TXID_DYNAMIC_SESSION`).
  - Solo boot pairing state (`EDEDED` volatile boot vs retained `63E1E7`).

### 3.2 `E7_PAIR_TX2_RX2` (Frozen in Amendment 2, `EIG = 0.7791 bits`)
- **Devices:** `TX2 = 43 44 6B` (`[51, 54, 76, 80]`) paired with isolated `RX2 = 78 25 AB`.
- **Frozen `OP_ID` Prediction (`bytewise_add_mod256`):**
  - `(0x43 + 0x78) & 0xFF = 0xBB`
  - `(0x44 + 0x25) & 0xFF = 0x69`
  - `(0x6B + 0xAB) & 0xFF = 0x16`
  - **Predicted `OP_ID = BB 69 16`** (vs `carry24_BE = BB 6A 16`, `TX2+RX1 = A6 25 52`, `XOR = 3B 61 C0`).
- **Channel Collision Test:** Resolves whether `TX2` operates on `CH51` (its advertised `CH0`, colliding with RX bind CH51), shifts to `CH54` (`CH1`), or uses `CH52`.

### 3.3 `E9_CROSSPAIR_TX2_RX3` (`EIG = 0.7324 bits`)
- **Devices:** `TX2 = 43 44 6B` cross-paired with isolated `RX3 = FD B4 51`.
- **Frozen `OP_ID` Prediction (`bytewise_add_mod256`):**
  - `(0x43 + 0xFD) & 0xFF = 0x40`
  - `(0x44 + 0xB4) & 0xFF = 0xF8`
  - `(0x6B + 0x51) & 0xFF = 0xBC`
  - **Predicted `OP_ID = 40 F8 BC`** (tests factory-lock hypothesis and non-factory cross-pair channel/timing invariance).

### 3.4 `E10_HELDOUT_TX4_RX4` (Strictly Sealed — `UNRESOLVED`)
- **Status:** Strictly sealed and uninspected. Must remain sealed until `E6_TX2_RESTART` and `E7_PAIR_TX2_RX2` complete and a dedicated `predictions_tx4_rx4.json` bundle is committed with its SHA-256.
