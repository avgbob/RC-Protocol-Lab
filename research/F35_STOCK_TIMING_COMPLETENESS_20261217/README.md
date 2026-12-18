# F35 Stock Transmitter Timing Completeness Audit (2026-12-17)

Standalone, reproducible adversarial audit investigating whether MultiProtocol V13 reproduces the **complete stock SAYZON F35 transmitter timing behavior**—not merely its frequency set and traversal order—and whether any unmodeled stock timing, phase, adaptation, or receiver-synchronization mechanism compensates for the channel-selective recovery behavior observed in earlier HOPDIAG audits.

## Contents

| File | Description |
|---|---|
| `ENGINEERING_VERDICT.md` | Executive engineering verdict across all 5 candidate outcomes, epistemic tags, and hardware-testing recommendation |
| `STOCK_TIMING_RECONSTRUCTION.md` | Independent raw timing reconstruction of stock TX1 (`08 00 92`), TX2 (`08 00 B1`), bind->flight, and SGF22/J20/T28/CX-10 cross-family captures |
| `STOCK_V11_V13_TIMING_COMPARISON.csv` | Complete 8-slot schedule comparison and 9-covariate matrix across stock TX1/TX2, V11/V13 nominal & physical on-air, and HOPDIAG stock-like |
| `STOCK_ADAPTATION_EVIDENCE.md` | Systematic search for adaptive stock TX behavior across 129,889 flight packets, including the newly identified +11 µs response-dependent `pkt2` shift |
| `RECEIVER_SYNCHRONIZATION_HYPOTHESES.md` | Quantitative evaluation of 7 competing receiver synchronization mechanisms using valid HOPDIAG 3.4.1 E1/E2 blackout data |
| `STOCK_SCHEDULE_RECOVERY_MODEL.md` | Counterfactual replay of reconstructed stock schedules vs. V11/V13 across 7 impairment regimes, all 6 cyclic traversals, and the 81-point nonlinear cliff sweep |
| `TIMING_PHASE_SENSITIVITY.csv` | Slot-spacing sweep (-25 to +25 µs, including +8 µs = +64 µs/tour), RX oscillator tolerance (±0.5% to ±5%), and loss-start slot sensitivity |
| `PROVENANCE.md` | Source file paths, git commits, and SHA-256 checksums |
| `scripts/analyze_stock_timing.py` | Deterministic raw-log reconstruction and E1/E2 constraint script |
| `scripts/simulate_stock_recovery_model.py` | Deterministic counterfactual schedule replay and phase sensitivity script |
| `data/` | Generated JSON/CSV artifacts (`stock_timing_reconstruction.json`, `tx1_tx2_per_file_timing.csv`, `receiver_sync_e1_e2_analysis.json`, `stock_recovery_simulation_summary.json`) |

## Reproduce Byte-for-Byte

From any clean checkout of `RC-Protocol-Lab`:

```bash
OUT=/tmp/f35_stock_timing_repro
python3 research/F35_STOCK_TIMING_COMPLETENESS_20261217/scripts/analyze_stock_timing.py \
  --repo-root . --output-dir "$OUT"
python3 research/F35_STOCK_TIMING_COMPLETENESS_20261217/scripts/simulate_stock_recovery_model.py \
  --input-json "$OUT/data/stock_timing_reconstruction.json" --output-dir "$OUT"
```

All generated CSV and JSON files match the committed copies byte-for-byte.
