# Unbiased F35 Discovery Replay

**Script:** `hopdiag_discovery/f35_replay.py`  
**Output Artifact:** `benchmarks/f35_replay_results.json`  
**Corpus Fixture:** `fixtures/historical/f35_sgf22_corpus.json` (extracted from `research/F35_SGF22_FINAL_20261217/EVIDENCE_MATRIX_FINAL_20261217.md`)

No F35 formulas, constants, or TX IDs are privileged in the engine. Every rule below was recovered from general bounded hypothesis families.

---

## 1. Epistemic Labels by Stage

| Discovery Stage | Evidence Label | Source |
|---|---|---|
| Identity length & address CRC-8 | `HISTORICAL_REPLAY` | Stock TX1 `08 00 92` & TX2 `08 00 B1` bind/flight records |
| Frequency-table formula | `HISTORICAL_REPLAY` | Canonical 5×4 SGF22 table (`12, 42, 27, 57` … `24, 55, 39, 71`) |
| Sequence counter, PID & slot timing | `SYNTHETIC_SIMULATION` | Deterministic stream generated from documented `SGF22_nrf24l01.ino` spec |
| Hop-row & 8-bit wrap (historical pool) | `HISTORICAL_REPLAY` | TX1/TX2 seed + held-out direct row tests `B, C1, C2, D, F` |
| Hop-row & 8-bit wrap (generic grid) | `HISTORICAL_REPLAY` + `SYNTHETIC_SIMULATION` | TX1/TX2 seed + unrestricted candidate grid |
| Modulo-4 traversal selector | `HISTORICAL_REPLAY` (exploratory -> held-out prospective split) | `R1..R9` exploratory vs `R11..R14` held-out prospective |
| Receiver recovery cycle & timing bounds | `HISTORICAL_REPLAY` + `SYNTHETIC_SIMULATION` | Retain-one concordance + matched-gap E2 blackout summary |

---

## 2. Independent Recovery Results

1. **Identity Length & Address CRC (`HISTORICAL_REPLAY`):**
   - From stock TX1 (`55 08 00 92 14`) and TX2 (`55 08 00 B1 FD`) alone, `extract_identity_and_address_rule()` recovers:
     - `identity_length = 3`, `bind_payload_slice = [5, 8]`
     - `flight_address_rule = prefix=0x55+id[3B]=bind[5:8]+crc8(addr[0:4],poly=0x07,init=0x00,xor=0x00)` (unique match among standard CRC-8 presets).
2. **Frequency Table Formula (`HISTORICAL_REPLAY`):**
   - `discover_frequency_table_formulas()` recovers 20/20 exact:
     `b0 = 12 + 3*r; col[0] = b0; col[1] = b0 + 30 + (r >= 2); col[2] = b0 + 15; col[3] = b0 + 45 + (r >= 1) + (r >= 2)`.
3. **Sequence Arithmetic, PID & Timing (`SYNTHETIC_SIMULATION`):**
   - `recover_sequence_counters()` discovers the split-bit counter on `byte[0]` (bit 0 = sub-slot toggle, bits `[4:2]` = tour/slot counter).
   - `analyze_pid_relationships()` recovers `STRICT_INCREMENT_MOD4_EVERY_TX`.
   - `analyze_packet_timing()` recovers `packet_period_us = 3970.0`, `packets_per_dwell = 2`, `tour_period_us = 31760.0`, `rx_turnaround_median_us = 200.0`.

---

## 3. Does the Planner Independently Discover `08 02 F7`?

Starting from the **11 unbiased modular row hypotheses** (`all non-empty subsets of id[0..2] × {unwrapped, 8-bit wrapped} mod 5`) and seeding **only** with stock TX1 (`08 00 92 -> row 4`) and TX2 (`08 00 B1 -> row 0`), exactly **4 hypotheses survive**:
- `row_full_02_m5_o0`: `(id[0] + id[2]) % 5`
- `row_w8_02_m5_o0`: `uint8(id[0] + id[2]) % 5`
- `row_full_012_m5_o0`: `(id[0] + id[1] + id[2]) % 5`
- `row_w8_012_m5_o0`: `uint8(id[0] + id[1] + id[2]) % 5`

### A. On the Historical Direct-Row Candidate Pool (`HISTORICAL_REPLAY`)
`MinimaxSeparationPlanner` **independently selects `probe_08_02_F7` as its #1 experiment**:
- **Predicted partition:**
  - Row `0`: `row_full_02_m5_o0`, `row_w8_02_m5_o0`
  - Row `1`: `row_w8_012_m5_o0`
  - Row `2`: `row_full_012_m5_o0`
- **Rationale:** Guarantees eliminating `>= 2 / 4` hypotheses across 3 distinct outcome buckets on a single power cycle.
- **Outcome:** Historical observation for `08 02 F7` is Row `1`, immediately isolating `row_w8_012_m5_o0` (`uint8(id0+id1+id2) % 5`) in **1 experiment**.
- **Independent Confirmation:** The planner then automatically schedules `probe_08_01_91` (predicting Row `4`). Historical outcome is Row `4` -> status `CONFIRMED` in **2 total experiments**.

### B. On the Unrestricted Generic Candidate Grid (`HISTORICAL_REPLAY` + `SYNTHETIC_SIMULATION`)
When non-historical grid probes are also available, `MinimaxSeparationPlanner` discovers an **even stronger 4-way separator**, `probe_80_03_80` (`80 03 80`), which partitions all 4 surviving hypotheses into **4 distinct rows**:
- Row `0`: `row_w8_02_m5_o0`
- Row `1`: `row_full_02_m5_o0`
- Row `3`: `row_w8_012_m5_o0`
- Row `4`: `row_full_012_m5_o0`
This guarantees worst-case **1 survivor in 1 experiment** regardless of which hypothesis is true—confirming that the planner optimizes mathematically from first principles rather than memorizing `08 02 F7`.

---

## 4. Modulo-4 Traversal Selector & Receiver Recovery

- **Exploratory split (`R1..R9`, all `id0=08, id1=00`):** `discover_traversal_selectors()` leaves **8 consistent selectors** alive (`id[2]`, `id[0]+id[2]`, `id[1]+id[2]`, `id[0]+id[1]+id[2]` under `sum` and `xor` mod 4), proving why exploratory same-prefix tests cannot distinguish `id0/id1` participation or `sum` vs `xor`.
- **Held-out prospective split (`R11 2F 00 3D`, `R12 08 00 93`, `R13 09 00 91`, `R14 08 05 92`):** Narrows the 8 survivors to **1 unique selector**: `sel_sum_012_m4` = `(id[0]+id[1]+id[2]) % 4 -> 4/4 classes observed`.
- **Recovery cycle & timing bounds:** `score_recovery_cycles()` recovers the exact ascending cycle `[24, 39, 55, 71]` (`kendall_tau_like = 1.0`). `infer_receiver_timing_bounds()` recovers `T_loss ∈ [35.0, 45.0] ms`, `T_dwell_est = 13.75 ms`, and `frozen_vs_advancing_diff_steps = 0.0` on matched gap durations (`45 ms`, `85 ms`).
