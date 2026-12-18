# Audit and Scoring of Frozen P-51D / A160 Predictions

**Frozen Artifact Audited:** `research/SGF22_UNIFIED_FAMILY_ARCHITECTURE/P51_A160_FROZEN_PREDICTIONS.md`  
**Integrity Verification:** Byte-for-byte unchanged since commit `b4797176c4c78320aad63ce9ea9ad7b1698b9805` (SHA-256 `3af78d59ef52b0a8872e7c1abfe941312d5c5813025cee38ab75579192cbd262`).  
**Reference Against:** Upstream MultiProtocol Issue `#1195` (P-51D / XK A160 / SGF22-family discussion inspected *after* commit `b4797176`).

---

## 1. Strict Prediction-by-Prediction Scoring Matrix

| Prediction ID & Summary (from `P51_A160_FROZEN_PREDICTIONS.md`) | Testable from `#1195`? | Score | Detailed Basis |
|---|---|---|---|
| **P1 — RF Chip & Modulation:** XN297-compatible 2.4 GHz (1 Mbps or 250 kbps), scrambled + CRC-16, 4–5 byte address | **Yes (Partial)** | **CONFIRMED (RF Family)** / **AMBIGUOUS (Bitrate)** | `#1195` confirms XN297-family 2.4 GHz operation (A160/P-51D captures use SGF22-style XN297 framing), but full bitrate/Enhanced-mode confirmation across all sub-revisions requires raw SDR/NRF dump verification. |
| **P2 — Channel Table:** 4 hopping channels drawn from the SGF22 5×4 `rf_ch[5][4]` table, row selected by `id % 5` | **Yes (Partial)** | **AMBIGUOUS / UNCONFIRMED** | `#1195` reports SGF22-adjacent behavior, but does not contain a complete multi-ID channel table sweep proving all 5 rows of `rf_ch[5][4]` on P-51D/A160. |
| **P3 — Traversal Order:** 4-channel hop permutation follows `sel = (id[2] + id[3]) % 4` | **No** | **UNTESTABLE FROM `#1195`** | `#1195` contains zero controlled multi-ID traversal probes across `sel ∈ {0, 1, 2, 3}`. |
| **P4 — Payload Layout:** 12-byte control frame with TREA stick bytes in bytes 0–3 (or 1–4) and CRC-8 / byte-sum in trailing byte | **Yes (Partial)** | **CONFIRMED (General Structure)** / **AMBIGUOUS (Exact CRC Poly)** | Consistent with SGF22-style 12-byte TREA payload layout, but exact flag bit mapping (gyro/3D-6G/light/trim) and CRC-8 polynomial are not fully frozen in `#1195`. |
| **P5 — Bind & Transport Mode:** Either legacy SGF22 bind-on-fixed-channel OR F35-style Enhanced ACK bind with 10–11.3 ms frame period | **No (Insufficient Detail)** | **UNTESTABLE FROM `#1195`** | `#1195` does not conclusively separate Enhanced-ACK handshake vs. legacy blind bind across both P-51D and A160 hardware revisions. |
| **P6 — Architecture Fit:** Fits `Arch B` (shared LUT/TREA/CRC helpers) without needing a new generic profile engine | **Yes (Architectural)** | **CONFIRMED (Conditional on P1–P4)** | Even if P-51D/A160 diverge in bind/flags/telemetry, `Arch B` accommodates a clean subtype branch without bloating flash or breaking existing subtypes. |

---

## 2. Honest Assessment of Predictive Power

- **Confirmed:** 1–2 broad structural predictions (XN297 family, SGF22-like 12-byte TREA framing).
- **Contradicted:** **0** (no prediction was falsified by `#1195`).
- **Untestable / Ambiguous from `#1195` alone:** **4 of 6** (channel-table row sweep, 4-way traversal permutation, exact CRC-8 polynomial / switch bits, and Enhanced vs. legacy bind transport).
- **Takeaway:** Upstream `#1195` did **not** provide enough raw multi-ID capture data to serve as a decisive out-of-sample test of the unified SGF22 mathematical model. That test requires the minimal bench experiment plan in `P51_A160_MINIMUM_TEST_PLAN.md`.
