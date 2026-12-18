# Standalone Engineering Handoff Package — Passive RF Protocol Research

**Repository:** `avgbob/RC-Protocol-Lab`  
**Branch:** `research/engineering-handoff-package`  
**Baseline Research Commit:** `ff96ed7f22a054e85844ae5efa4e57f60cfa0324` (Amendment 4 — `E2_RX3_SOLO` blind scoring PASS)  
**Epistemic Progress (`DERIVED`):** `79.0%` protocol entropy resolved (`11.3148 bits` -> `2.3782 bits`; `12 / 31` competing hypotheses falsified across 3 independent TX/RX pairs; Unit 4 `TX4`/`RX4` remains strictly sealed).

---

## 1. Strict Scope Boundary (NO Transmitter Firmware)

- **Included:** Complete passive RF protocol specification, verified mathematical relationships, chronological prospective predictions and blind validation outcomes, curated reference packet vectors, zero-dependency host-side Python reference encoder/decoder and automated test suite, measured timing distributions, structured uncertainty register, claim-by-claim evidence provenance matrix, analytical hardware compatibility assessment, and a safety-first motor-disconnected bench validation checklist.
- **Explicitly Excluded:** This package contains **ZERO transmitter firmware** (no `.c`, `.h`, `.cpp`, or `.ino` files; no MultiProtocol TX module code; no radio-register TX driver; no flashing or active-transmission instructions). All Python code under `codec/` and `tests/` is strictly offline host-side packet verification and regression testing.
- **Preservation Guarantee:** All prior research under `research/HOPDIAG_PROTOCOL_FINGERPRINT_DB/` (including `SHA256SUMS.txt` `83/83 OK` and `validation/implementation_test_vectors.json` SHA-256 `f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d`) is preserved 100% byte-for-byte untouched.

---

## 2. Epistemic Classification Legend

Every technical claim, parameter, formula, timing figure, and compatibility statement in this package is tagged with one of four explicit labels:

| Tag | Meaning |
|---|---|
| **`MEASURED`** | Directly observed in raw passive RF bench captures with cited archive/log SHA-256, segment ID, and packet counts. |
| **`DERIVED`** | Exact mathematical or statistical consequence of `MEASURED` data, verified by offline host codec, CRC, or Bayesian/Rayleigh calculation. |
| **`INFERRED`** | Plausible engineering hypothesis consistent with current bench evidence, but not yet directly isolated or uniquely proven. |
| **`UNRESOLVED`** | Open question, untested operational boundary, or competing explanation requiring future passive bench verification. |

---

## 3. Package Manifest

| File | Purpose |
|---|---|
| `README.md` | Executive overview, scope boundary, epistemic legend, manifest, and verification commands. |
| `01_PROTOCOL_SPECIFICATION.md` | Complete PHY, coding pipeline, dual-CRC, frame layouts, split-frequency bind, and confirmed vs unresolved fields. |
| `02_MATHEMATICAL_RELATIONSHIPS.md` | Verified `OP_ID` mod-256 addition, RX byte-6 checksum, outer CCITT, inner MODBUS, PN9/FEC/interleaver equations, and falsified models. |
| `03_PROSPECTIVE_PREDICTIONS_AND_VALIDATIONS.md` | Chronological preregistration record (`10865f63` through `ff96ed7f`), Amendment 2 attribution correction, `RX3` blind 6/6 PASS, and pending frozen predictions. |
| `04_REFERENCE_PACKET_VECTORS.md` | Human-readable catalog of all 14 verified reference packet vectors across Units 1–3. |
| `vectors/reference_packet_vectors.json` | Machine-readable JSON of all 14 verified vectors with E7-aligned, `cfcfcfcf`-shifted, and full 36B wire representations. |
| `codec/__init__.py`, `codec/reference_codec.py` | Zero-dependency Python 3 host reference encoder, Viterbi decoder, CRC verifier, and alignment helpers (offline verification only). |
| `tests/test_handoff_codec_and_vectors.py` | Automated regression suite (`pytest` and `unittest` compatible) verifying bit-exact codec roundtrips, error recovery, provenance, and zero-firmware compliance. |
| `05_MEASURED_TIMING_DISTRIBUTIONS.md` | Cross-unit TX bind, TX operational, RX CH51 superframe timing distributions, oscillator ppm scaling, and `102.4 ms` caution. |
| `data/timing_distributions.json` | Machine-readable timing statistics for Units 1–3. |
| `06_UNCERTAINTIES_AND_COMPETING_EXPLANATIONS.md` | Residual `2.3782 bits` entropy across 8 domains, competing hypotheses, and ranked EIG experiments (`E6` -> `E7` -> `E9` -> sealed `E10`). |
| `07_EVIDENCE_PROVENANCE_MATRIX.md` | Claim-by-claim audit table linking every claim to commit SHA, capture SHA-256, packet count, and verification JSON. |
| `data/provenance_matrix.csv` | Machine-readable CSV version of the provenance matrix. |
| `08_HARDWARE_COMPATIBILITY_ASSESSMENT.md` | Analytical PHY/silicon compatibility assessment (CC2500 vs nRF24L01+/BK242x/XN297 vs CYRF6936/A7105; no firmware). |
| `09_MOTOR_DISCONNECTED_VALIDATION_CHECKLIST.md` | Safety-first, motor-disconnected passive acquisition and future bench gating checklist. |
| `SHA256SUMS.txt` | Cryptographic SHA-256 manifest covering every file in `research/ENGINEERING_HANDOFF_PACKAGE/`. |

---

## 4. Quick-Start Verification Commands

Run from `research/ENGINEERING_HANDOFF_PACKAGE/`:

```bash
# 1. Verify package file integrity
sha256sum -c SHA256SUMS.txt

# 2. Run standalone host codec & vector regression suite (zero external dependencies)
python3 -m unittest discover -s tests -p "test_*.py" -v

# Or with pytest (when installed)
PYTHONPATH=. pytest -q tests/

# 3. Verify preserved baseline research integrity (83/83 OK)
(cd ../HOPDIAG_PROTOCOL_FINGERPRINT_DB && sha256sum -c SHA256SUMS.txt && python3 -m unittest discover -s tests -p "test_*.py")
```
