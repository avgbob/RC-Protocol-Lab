# SGF22 Protocol Family — Unified Algorithm Recovery & Architecture Investigation

This standalone research package investigates whether the SGF22 protocol family (SG F22, ParkTen F22S, KF700 J20, FMS T28, FX922, SGF22-CX10, SAYZON F35, and candidate `#1195` V214 P-51D / A160) represents variations of a common OEM protocol lineage and evaluates unified implementation architectures and flash costs.

## Package Contents (18 Deliverables + Reproducible Code & Data)

| File | Description |
|---|---|
| `EXECUTIVE_SUMMARY.md` | Core verdict and direct answers to all 10 Section 15 engineering questions |
| `SGF22_FAMILY_INVENTORY.csv` | Complete variant inventory separating in-family vs. superficial XN297 collisions |
| `PROTOCOL_FIELD_COMPARISON.csv` | Byte-by-byte and timing comparison across all 6 SGF22 variants + legacy CX10 |
| `COMMON_RULES_EVIDENCE_MATRIX.csv` | Evidence classification (`MEASURED` / `DERIVED` / `SIMULATED` / `INFERRED` / `UNRESOLVED`) |
| `FREQUENCY_GENERATION_ANALYSIS.md` | 5×4 table formula search, non-Sturmian Band 3 proof, CX-10 separation |
| `IDENTITY_AND_TRAVERSAL_ANALYSIS.md` | `sum8 % 5` & `sum8 & 3` mod-4 audit, chance probabilities, XN297Dump defects |
| `PACKET_ARCHITECTURE_ANALYSIS.md` | Primary-capture bind/flight layouts & Gen-1 (12B) -> Gen-2 (9B) structural test |
| `TIMING_AND_SEQUENCE_ANALYSIS.md` | Raw OTA timing across all variants + F35 calibration & Dec 17 confirmation synthesis |
| `BINDING_AND_ADDRESSING_ANALYSIS.md` | Fixed vs. CRC-8 flight addressing, `A0/A1` handshake, bind state-machine analysis |
| `TELEMETRY_AND_FEATURE_MAP.csv` | Confirmed vs. inherited feature bits and telemetry decoders |
| `PROTOCOL_ANCESTRY_ANALYSIS.md` | Multi-generation OEM lineage matrix, timeline, and post-freeze `#1195` status |
| `P51_A160_FROZEN_PREDICTIONS.md` | **Immutable** timestamped 16-field pre-inspection predictions (commit `b4797176`) |
| `UNIFIED_IMPLEMENTATION_DESIGN.md` | Comparison of Architectures A, B (recommended), and C with C structs & pseudocode |
| `FLASH_COST_AND_REGRESSION_ANALYSIS.md` | Isolated C11 compile-size benchmark results & T18 / T-Lite AIR flash budget impact |
| `GENERALIZED_HOPDIAG_PLAN.md` | Minimal `PROF/ADDR/TPL/MASK` parameterization of HOPDIAG 3.4.1 (design only) |
| `COUNTEREXAMPLES_AND_UNRESOLVED_QUESTIONS.md` | Preserved counterexamples, scope limits, and open anomalies |
| `MINIMUM_FUTURE_EXPERIMENTS.md` | Ranked next experiments by information gained / effort |
| `PASCAL_TECHNICAL_SUMMARY.md` | Concise, evidence-grounded update ready to share with Pascal (not posted) |
| `scripts/` | `analyze_frequency_algorithms.py`, `analyze_family_packets_and_timing.py` |
| `experiments/compile_size/` | Isolated C11 Arch A/B/C benchmark + 12/12 byte-equivalence test |
| `data/` | Generated JSON datasets (`frequency_algorithm_analysis.json`, `family_packets_and_timing.json`, `compile_size_results.json`) |
| `PROVENANCE.md`, `SHA256SUMS.txt` | Source commits, freeze hash, and full package checksums |

## Reproducing Generated Artifacts

```bash
python3 research/SGF22_UNIFIED_FAMILY_ARCHITECTURE/scripts/analyze_frequency_algorithms.py
python3 research/SGF22_UNIFIED_FAMILY_ARCHITECTURE/scripts/analyze_family_packets_and_timing.py
python3 research/SGF22_UNIFIED_FAMILY_ARCHITECTURE/experiments/compile_size/run_compile_size.py
```
