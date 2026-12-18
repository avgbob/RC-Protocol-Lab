# 09 — Motor-Disconnected Bench Validation Checklist

This checklist enforces a **safety-first, passive-first** verification workflow. No active RF transmission or firmware execution is authorized or included in this handoff package. Verification gates below explicitly distinguish `MEASURED` bench requirements, `DERIVED` integrity checks, and `UNRESOLVED` gating criteria.

---

## 1. Mandatory Physical Safety Prerequisites (Non-Negotiable)

- [ ] **Propellers Physically Removed:** Remove all propellers from every test aircraft before applying battery or bench power.
- [ ] **Motors Physically Disconnected / Isolated:** Physically unplug motor leads (or isolate ESC power/signal rails) so zero mechanical torque can be produced under any receiver state, bind fault, or failsafe condition.
- [ ] **Current-Limited Bench Supply (Recommended):** Power test boards via a current-limited bench supply or verified low-C bench LiPo inside a fire-safe tray.
- [ ] **No Flight-Ready Airframes:** Never run bench RF experiments on an armed, propped, or flight-ready aircraft.
- [ ] **RF Attenuation / Isolation:** Keep test TX/RX units physically separated from unintended aircraft (all non-test transmitters and aircraft MUST be powered OFF with batteries unplugged).

---

## 2. Host Software & Integrity Pre-Flight Gates (`DERIVED`)

Run from `research/ENGINEERING_HANDOFF_PACKAGE/` before any bench session:

- [ ] **Handoff Package Checksums:** `sha256sum -c SHA256SUMS.txt` -> **100% OK**.
- [ ] **Preserved Research Checksums:** `(cd ../HOPDIAG_PROTOCOL_FINGERPRINT_DB && sha256sum -c SHA256SUMS.txt)` -> **83/83 OK** (untouched).
- [ ] **Original Implementation Test Vectors Hash:** Confirm `validation/implementation_test_vectors.json` SHA-256 equals `f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d`.
- [ ] **Standalone Host Codec & Vector Tests:** `python3 -m unittest discover -s tests -p "test_*.py" -v` -> **100% PASS** (0 failures, 0 errors, bit-exact on all 14 vectors).
- [ ] **Zero-Firmware Compliance:** Verified automatically by test suite (no `.c`, `.h`, `.cpp`, `.ino` files in handoff package).

---

## 3. Passive RF Acquisition Verification Checklist (`MEASURED` & `DERIVED`)

- [ ] **Powered-Off Baseline Negative Control (`MEASURED`):** Record `>= 5–10 s` on target channel (CH50/CH51/CH52) with ALL test TX and RX units powered OFF -> must yield **`0` valid packets**.
- [ ] **Off-Channel Negative Control — CH49 (`MEASURED`):** Verify CH49 yields **`0` valid packets** (confirms selectivity and absence of strong adjacent-channel bleed).
- [ ] **Solo Device Isolation Invariant (Amendment 2 Rule):** Never infer physical device identity from another device's advertised pairing field. Every TX and RX unit must be verified in a solo powered-on capture with all other units powered OFF.
- [ ] **Sync Alignment Verification (`DERIVED`):** Confirm whether capture used `E6E7E7E7E7` (0-bit shift), `cfcfcfcf` (1-bit shift -> apply `align_cfcfcfcf_to_e7`), or `373f3f3f` (5-bit early offset).
- [ ] **Outer CRC-16/CCITT Pass Rate (`MEASURED` / `DERIVED`):** Expect `>= 99%` on high-RSSI solo captures (`RSSI >= -65 dBm`); inspect any invalid frames for mid-frame fade vs sync misalignment.
- [ ] **Inner CRC-16/MODBUS Separation (`DERIVED`):** Confirm `100%` pass on valid TX frames (`BIND_TX`, `OPERATIONAL_TX`) and `0%` pass on RX `BIND_ACK_RX` frames.
- [ ] **RX Byte-6 Checksum Check (`DERIVED`):** On all `BIND_ACK_RX` frames, verify `pt[6] == sum(pt[1:6]) & 0xFF`.
- [ ] **RSSI & Timing Sanity (`MEASURED`):** Log median RSSI (`p10/p50/p90`), short `Δt`, silent gap, superframe, and generalized `20–500 ms` Rayleigh scan (do NOT assume `102.4 ms` is protocol-native).
- [ ] **Archive Immutability:** Compute SHA-256 of every raw capture log/archive immediately after acquisition and store only sanitized summaries/hashes in git (never commit raw personal logs or PC paths).

---

## 4. `UNRESOLVED` Behavior Gating Criteria (Before Any Future Active Evaluation)

All items below remain `UNRESOLVED` and MUST be completed and cryptographically scored before any active bench TX evaluation is even considered:

1. [ ] **`E6_TX2_RESTART` (`EIG = 1.2259 bits`):** Resolves `TX_ID` power-cycle persistence and solo-TX boot pairing state (`EDEDED` vs retained `RX_ID`).
2. [ ] **`E7_PAIR_TX2_RX2` (`EIG = 0.7791 bits`):** Verifies frozen `OP_ID = BB 69 16` and resolves `TX2` CH51 operational vs RX bind collision.
3. [ ] **`E9_CROSSPAIR_TX2_RX3` (`EIG = 0.7324 bits`):** Verifies frozen `OP_ID = 40 F8 BC` and resolves factory-lock vs open cross-pairing.
4. [ ] **`E10_HELDOUT_TX4_RX4` (Sealed):** Commit frozen `predictions_tx4_rx4.json` with SHA-256, then score blind out-of-sample.
5. [ ] **Control & Hop-Order Completeness:** Isolated passive captures mapping all `pt[9..11]` switch/trim/gyro bits and synchronized multi-channel operational hop visit order.
