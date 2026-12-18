# 05 — Measured Timing Distributions

Machine-readable companion: `data/timing_distributions.json`. All direct bench intervals are `MEASURED`; oscillator ppm ratios are `DERIVED`; underlying hop-cycle visit order and `102.4 ms` gating root cause remain `UNRESOLVED`.

---

## 1. Transmitter Bind Cadence (CH50 — 2450 MHz, `MEASURED`)

| Unit | `TX_ID` | Measured Base Slot | Additional Observed Clusters / Metrics | Source Archive |
|---|---|---|---|---|
| **`TX1`** | `22 E4 56` | `5,359 µs` (median) | `2× = 10,665 µs` (59.5%), `3× = 16,014 µs` (13.5%), listen gap `50,692 µs` (26.4%) | `AUTO_SCAN_01(20261218-164213).log` & `FRESH_BIND_VALIDATION` |
| **`TX2`** | `43 44 6B` | `5,340 µs` (seg 3) / `5,341 µs` (seg 7) | `-19 µs` (`-3,545.4 ppm` vs `TX1`); generalized Rayleigh `R_max = 0.0118..0.0146` (flat, no `102.4 ms` gating) | `rxtxbeacon.zip` (`03_CH50.log`, `07_CH50.log`) |
| **`TX3`** | `1A FD 28` | `5,319 µs` (min `Δt` in `A010`) | Median `Δt = 15,808.5 µs` (`3×` slot in `A010`, `139/139` exact matches) | `hdng-passive/1` (`A010`, `A017`) |

---

## 2. Transmitter Operational Cadence & Duplicate Tail (CH52 — 2452 MHz, `MEASURED`)

- **Unit 1 (`TX1`, `AUTO_SCAN_01`, `n = 30,473` intervals):**
  - `1×` slot median: **`5,005 µs`** (`p10–p90: 4,857–5,154 µs`, `n = 5,826`)
  - `2×` slot median: **`10,013 µs`** (`n = 18,211`)
  - `3×` slot median: **`15,262 µs`** (`n = 6,006`)
  - Back-to-back double-transmission start-to-start spacing: **`~1,152 µs`** (~36 bytes including ~4-byte PA-off gap).
- **Unit 3 (`TX3`, `hdng-passive/1` `A022` & `A023`):**
  - Exact duplicate-tail bit offset: **`+329 bits = 1,316 µs`** at `250 kbps` (observed on `3/3` valid frames in `A022` and `24/74` valid frames in `A023`).
  - `A023` generalized `20–500 ms` Rayleigh scan: `R_max = 0.8296` at `T_max = 102.4 ms`.
- **Full 4-Channel Hop Cycle (`UNRESOLVED`):** Whether the full 4-channel hop cycle is `20.0 ms` (`4 × 5.0 ms`), `10.0 ms`, or another dwell schedule requires synchronized multi-channel capture across all four advertised channels.

---

## 3. Receiver Solo CH51 Beacon Distributions (`MEASURED` & `DERIVED`)

| Aircraft / `RX_ID` (`pt[6]`) | Short `Δt` (med) | Silent Gap (med) | 17-Slot Superframe (med) | Burst-Start Rayleigh `R` | Gen. `20–500 ms` `R_max` @ `T_max` | `R(102.4 ms)` |
|---|---:|---:|---:|---:|---:|---:|
| **Aircraft A / `RX1` `63E1E7` (`D3`)** | `6,389.0 µs` (`p10–p90: 6,351–6,610`) | `38,815.0 µs` (`p10–p90: 38,729–45,176`) | `109,718.0 µs` (`n=136`) | `0.9872` | `0.3648` @ `109.72 ms` | `0.0314` |
| **Aircraft B / `RX2` `7825AB` (`F0`)** | `6,384.0 µs` (`p10–p90: 6,346–6,601`) | `38,783.0 µs` (`p10–p90: 38,710–45,145`) | `109,634.5 µs` (`n=136`) | `0.9923` | `0.3546` @ `109.62 ms` | `0.0208` |
| **Aircraft C / `RX3` `FDB451` (`AA`)** | `6,410.5 µs` (`min–max: 6,323–6,676`, `n=246`) | `39,008.0 µs` (`min–max: 26,016–45,479`, `n=31`) | `110,154.0 µs` (`n=28`) | `0.9201` | `0.3673` @ `110.294 ms` | `0.0218` |

### Cross-Unit Oscillator Tolerance (`DERIVED`)

| Pairwise Comparison | Short `Δt` Offset | Silent Gap Offset | 17-Slot Superframe Offset | Engineering Interpretation (`DERIVED`) |
|---|---:|---:|---:|---|
| **Aircraft B vs Aircraft A** | `-782.6 ppm` (med) / `-899.9 ppm` (mean) | `-824.4 ppm` (med) / `-863.2 ppm` (mean) | `-761.0 ppm` (med) / `-943.2 ppm` (mean) | Uniform ~`-0.08%..-0.09%` scaling across all three features confirms identical firmware schedule with ceramic/RC resonator tolerance. |
| **Aircraft C vs Aircraft A** | `+3,365.2 ppm` | `+4,972.3 ppm` | `+3,973.8 ppm` | Uniform ~`+0.40%` scaling above Aircraft A across slot, gap, and superframe. |
| **Aircraft C vs Aircraft B** | `+4,151.0 ppm` | `+5,801.5 ppm` | `+4,738.5 ppm` | Uniform ~`+0.47%..+0.58%` scaling above Aircraft B. |

---

## 4. Explicit Caution on `102.4 ms` Periodicity (`MEASURED` / `UNRESOLVED`)

- **Do NOT assume `102.4 ms` is a universal protocol timing constant.**
- **Evidence (`MEASURED`):**
  - On all three solo RX beacons (`RX1`, `RX2`, `RX3`), `R(102.4 ms) = 0.0208 .. 0.0314` (purely flat; the true RX periodicity is the ~`109.6–110.3 ms` 17-slot superframe).
  - On `TX2` solo CH50 bind beacons (`rxtxbeacon.zip`), `R_max = 0.0118 .. 0.0146` (flat).
  - In contrast, strong `102.4 ms` periodicity (`R = 0.83 .. 0.99`) appeared on off-channel/non-primary captures (CH55/63/77/81 bleedthrough in `cumulative_rf_schedule_results.json`) and `A023` (`R = 0.8296`).
- **Root Cause (`UNRESOLVED`):** `102.4 ms` equals `100 TU` (standard IEEE 802.11 Wi-Fi beacon interval = `102.400 ms`). Candidate causes include nearby 2.4 GHz Wi-Fi beacons gating sniffer detection, receiver AGC behavior, or a transmitter-side excursion. No single cause is attributed until tested in an RF-shielded environment.
