# Preregistration Amendment 2: Controlled RX Isolation, Attribution Correction, Additive Checksum Discovery & Conditional EIG Recomputation

**Amendment ID:** `AMENDMENT_20261218_RX_ISOLATION_AND_CHECKSUM`  
**Timestamp:** 2026-12-18 15:25 EST (UTC-5)  
**Branch:** `research/hopdiag-protocol-fingerprint-db`  
**Supersedes assumption in:** `AMENDMENT_20261218_TX2_RX2_BEACON` (commit `18c36f5319beef3c3036a6b6e3b1c2011c255b82`)  
**Preserved untouched (byte-for-byte):** Original preregistration (`10865f63`), Amendment 1 (`18c36f53`), `validation/implementation_test_vectors.json`, and all earlier reports/tests.  
**Held-out isolation status:** `TX4`/`RX4` and `RX3` remain **strictly uninspected** (`tx4_rx4_inspected = false`, `rx3_inspected = false`).

---

## 1. Executive Summary & Attribution Correction

Controlled powered-isolation captures in `RX_ID_ISOLATION_20261218-150504.zip` (**7,775 / 7,775 = 100.00%** outer-CRC-valid CC2500 beacons on CH51) supersede the receiver-identity assumption used in Amendment 1 (`18c36f53`):

- **Aircraft A (`RX1`):** `RX_ID = 63 E1 E7`, byte 6 = `D3`, outer CRC-16/CCITT = `0x3EA0` — 100% persistent across power cycles (`MEASURED`).
- **Aircraft B (`RX2`):** `RX_ID = 78 25 AB`, byte 6 = `F0`, outer CRC-16/CCITT = `0x7C25` — 100% persistent across power cycles (`MEASURED`).
- **Powered-off negative control (`01_BASELINE.log`):** exact **0** packets (`MEASURED`).
- **Simultaneous both-powered (`04_BOTH_AIRCRAFT.log`):** both `63 E1 E7` (**1,387** frames) and `78 25 AB` (**912** frames) decoded simultaneously on CH51 (`MEASURED`).
- **New byte-6 additive checksum:** `pt[6] == sum(pt[1:6]) & 0xFF` matches both Aircraft A (`D3`) and Aircraft B (`F0`) exactly (`DERIVED`, frozen for blind test on `RX3`).

### Why Amendment 1 Misattributed `rxtxbeacon.zip`
In Amendment 1 (`18c36f53`), `rxtxbeacon.zip` captured `TX2` (`43 44 6B`) alongside an active aircraft transmitting `63 E1 E7`. Because `TX2` advertised `63 E1 E7` in its `BIND_PAIRED` payload (`pt[9:12]`), Amendment 1 assumed the physical aircraft powered on was `RX2` without first running a solo powered-isolation capture. That single unverified assumption erroneously drove `P(H_RXID_FIXED_GLOBAL)` to `0.9259`, falsified `H_RXID_UNIQUE_STABLE`, and collapsed cross-pairing EIG by 84.7%.

- **Corrected attribution of `rxtxbeacon.zip`:** `TX2` (`43 44 6B`, advertised channels `[51, 54, 76, 80]`) was captured alongside **Aircraft A / `RX1` (`63 E1 E7`)** (`MEASURED` / `DERIVED`). Incidentally, this means `TX2` had already paired with / advertised `RX1`'s identity (`INFERRED` evidence against `H_BIND_FACTORY_LOCKED`, pending operational link confirmation).
- **Mandatory HOPDIAG Attribution Invariant:** *Never infer a physical receiver's identity from a transmitter's advertised pairing field. Physical device identity MUST be established by a solo powered-isolation capture paired with a powered-off negative control.*
- **Analyzer note (`multi_device_analyzer.py`):** The frozen v1 analyzer classified Aircraft B's valid `20CADE7825ABF0...` frames as `UNKNOWN_VALID` because its `BIND_ACK_RX` check expected Unit 1's `pt[6] == 0xD3`. Future HOPDIAG versions should match `pt[0:3] == 20CADE` with `pt[6] == sum(pt[1:6]) & 0xFF` (not modified here to preserve prior files byte-identical).

---

## 2. Independent Reproduction of `RX_ID_ISOLATION_20261218-150504.zip` (`MEASURED`)

- **Archive integrity:** `195,531` bytes, SHA-256 `919033cc952d137257dbd737fdc98a10150bcbd051c9ab3ceadaf74927a13d4b`, **12** entries, **0** nested ZIPs, **0** duplicate entries.
- **Totals:** `7,775 / 7,775` (`100.00%`) outer-CRC-valid (`7,728` zero-error + `47` Viterbi-recovered, `0` invalid, `0` inner MODBUS CRC, `0` duplicate tails). All timestamps below use the CC2652P hardware microsecond clock (`@raw` sequence field).

| Segment | File | CH | `@raw` | Valid (0-Err / Vit) | RX_ID (`b6`, CCITT) | RSSI (p10 / med / p90 dBm) | Short `Δt` Med | Silent Gap Med (n) | Superframe Med (R) | `R102.4` |
|---:|---|---:|---:|---|---|---:|---:|---:|---:|---:|
| 1 | `01_BASELINE.log` | 51 | 0 | 0 (0 / 0) | — (neg. control) | — | — | — | — | — |
| 2 | `02_AIRCRAFT_A.log` | 51 | 1,331 | 1,331 (1,331 / 0) | `63E1E7` (`D3`, `3EA0`) | `-57 / -41 / -41` | `6,389.0 µs` | `38,815.0 µs` (137) | `109,718.0 µs` (0.9872) | 0.0314 |
| 3 | `03_AIRCRAFT_B.log` | 51 | 1,386 | 1,386 (1,341 / 45) | `7825AB` (`F0`, `7C25`) | `-61 / -47 / -46` | `6,384.0 µs` | `38,783.0 µs` (137) | `109,634.5 µs` (0.9923) | 0.0208 |
| 4a | `04_BOTH_AIRCRAFT.log` | 51 | 2,299 | 1,387 (1,386 / 1) | `63E1E7` (`D3`, `3EA0`) | `-56 / -40 / -39` | `6,387.0 µs` | `38,819.0 µs` (141) | `109,710.0 µs` (0.9041) | 0.0245 |
| 4b | `04_BOTH_AIRCRAFT.log` | 51 | *(same)* | 912 (912 / 0) | `7825AB` (`F0`, `7C25`) | `-59 / -43 / -42` | `6,383.0 µs` | `38,793.5 µs` (106) | `109,694.0 µs` (0.5990) | 0.0479 |
| 4c | `04_BOTH_AIRCRAFT_STOP.log` | — | 1 | 1 (1 / 0) | `7825AB` (`F0`, `7C25`) | `-44 / -44 / -44` | — | — | — | — |
| 5 | `05_A_RESTART.log` | 51 | 1,341 | 1,341 (1,340 / 1) | `63E1E7` (`D3`, `3EA0`) | `-57 / -41 / -40` | `6,389.5 µs` | `38,802.0 µs` (137) | `109,742.5 µs` (0.9889) | 0.0300 |
| 6 | `06_B_RESTART.log` | 51 | 1,417 | 1,417 (1,417 / 0) | `7825AB` (`F0`, `7C25`) | `-39 / -33 / -32` | `6,383.0 µs` | `38,767.0 µs` (137) | `109,619.0 µs` (0.9922) | 0.0374 |

- **Simultaneous interleaving (`04_BOTH_AIRCRAFT.log`):** `1,043` ID switches across `2,299` valid frames (cross-ID spacing min `2,588 µs`, median `3,512 µs`, p90 `21,846.8 µs`). Aircraft A's ~3 dB stronger signal captures overlapping slots slightly more often (`1,387` vs `912`), confirming independent unsynchronized transmitters on CH51.
- **Oscillator variation vs protocol identity (`DERIVED`):** Comparing Aircraft B vs Aircraft A means across solo + restart:
  - Short beacon `Δt`: `6,383.5 µs` vs `6,389.25 µs` → **`-899.9 ppm`**
  - Silent gap: `38,775.0 µs` vs `38,808.5 µs` → **`-863.2 ppm`**
  - 17-slot superframe: `109,626.75 µs` vs `109,730.25 µs` → **`-943.2 ppm`**
  - Uniform `~-900 ± 40 ppm` scaling across every interval confirms **identical 17-slot superframe firmware** with ordinary ceramic/RC oscillator tolerance.

---

## 3. Byte-6 Additive Checksum & Cross-Frame Sweep

### 3.1 Receiver Beacon Byte 6 (`pt[6]`) & Frozen `RX3` Prediction
- **Aircraft A (`20 CA DE 63 E1 E7 D3 00..00 3E A0`):** `sum(pt[1:6]) & 0xFF = (0xCA + 0xDE + 0x63 + 0xE1 + 0xE7) & 0xFF = 0x2D3 & 0xFF = 0xD3` (**EXACT MATCH**).
- **Aircraft B (`20 CA DE 78 25 AB F0 00..00 7C 25`):** `sum(pt[1:6]) & 0xFF = (0xCA + 0xDE + 0x78 + 0x25 + 0xAB) & 0xFF = 0x2F0 & 0xFF = 0xF0` (**EXACT MATCH**).
- **Already falsified by A & B:** `sum(pt[0:6])` (`F3`/`10`), `sum(pt[3:6])` (`2B`/`48`), `xor(pt[1:6])` (`71`/`E2`), `xor(pt[0:6])` (`51`/`C2`), `xor(pt[3:6])` (`65`/`F6`), `-sum(pt[1:6])` (`2D`/`10`), `~sum(pt[1:6])` (`2C`/`0F`), and constant `0xD3`.
- **FROZEN PREDICTION FOR `RX3` (and all unseen aircraft, frozen before `RX3` inspection):**
  > For solo-isolated `RX3` on CH51 with `pt[0:3] == 20 CA DE`, byte 6 will satisfy **`pt[6] == sum(pt[1:6]) & 0xFF == (0xA8 + pt[3] + pt[4] + pt[5]) & 0xFF`**.  
  > *Falsification power:* 1-in-256 (`0.39%`) false-positive rate against non-additive CRC-8 / LFSR / LUT or weighted-linear alternatives.

### 3.2 Cross-Frame Additive-Checksum Sweep (All 10 Unique Verified Plaintexts)
Programmatic sweep over all 10 unique 15-byte verified plaintexts across `implementation_test_vectors.json`, `tx2_rx2_beacon_verification.json`, and `RX_ID_ISOLATION_20261218-150504.zip`:
- **`RX_BIND_ACK` (`N = 2`):** `pt[6] == sum(pt[1:6]) & 0xFF` is the **sole** exact contiguous additive/XOR checksum hit. Remaining bytes are marker `pt[1:3] = CA DE` and zero-padding `pt[7:13] = 00..00` (no inner MODBUS CRC).
- **`TX_BIND` (`N = 3`):** **0** unexplained bytes and **0** additive-checksum hits (all 15 bytes accounted for by `0x20`, inner MODBUS CRC `pt[1]`/`pt[12]`, `TX_ID`, 4-ch table, paired `RX_ID`, outer CCITT CRC).
- **`OP_CONTROL` (`N = 5`, Unit 1):** **0** additive-checksum hits. The only unexplained bytes are constant `pt[9:12] = 00 20 60` across all 5 throttle/steer changes, proving they are NOT a checksum over control axes `pt[5:9]`. Nor do they match `sum(OP_ID) = 0x87`, `sum(TX1) = 0x5C`, or `sum(RX1) = 0x2B`. Whether `pt[9:12]` are fixed mode/flag bytes or unit-dependent will be directly observed in `E7_PAIR_TX2_RX2`.

---

## 4. Audit of Previously Falsified Hypotheses & Eliminated Experiments

| Item | Amendment 1 Status (`18c36f53`) | Amendment 2 Status (Corrected) | Basis |
|---|---|---|---|
| `H_RXID_UNIQUE_STABLE` | Erroneously FALSIFIED (`0.0000`) | **RESTORED & LEADING (`0.8667`)** | `63E1E7 != 7825AB`, both power-cycle persistent |
| `H_RXID_FIXED_GLOBAL` | Erroneously `0.9259` | **FALSIFIED (`0.0000`)** | Directly refuted by controlled isolation |
| `H_RXID_DYNAMIC_SESSION` | Falsified via wrong assumption | **FALSIFIED (`0.0000`, verified)** | Both A & B persisted 100% across restarts |
| `E1_RX2_SOLO` | Marked `SATISFIED` prematurely | **Genuinely `SATISFIED` (`0.0000 bits`)** | `01_BASELINE` (0 pkts) + `03_AIRCRAFT_B` (1,386 pkts) |
| `E3_RX2_POWERCYCLE` | Marked `ELIMINATED` prematurely | **Genuinely `SATISFIED` (`0.0000 bits`)** | `05_A_RESTART` (1,341) + `06_B_RESTART` (1,417) |
| `E4_TX2_SOLO` | `SATISFIED` | **`SATISFIED` (`0.0000 bits`)** | `TX2_ID=43446B`, `[51,54,76,80]`; solo-boot check in `E6` |
| `E9_CROSSPAIR_TX2_RX3` | `DOWNGRADED_CONDITIONAL` (`0.6048 bits`) | **`RESTORED_ESSENTIAL` (`2.4094 bits`)** | **`3.98×` (+298.4%) EIG restoration** (see §5) |

---

## 5. Recomputed Posteriors, Conditional EIG & Cross-Pairing Reassessment

Recomputed from original preregistration priors (`COMPETING_HYPOTHESES.csv`) + all verified evidence (`TX1/RX1` + re-attributed `rxtxbeacon.zip` + `RX_ID_ISOLATION`). Total campaign entropy fell `11.3148 → 5.9313 bits` (`+5.3835 bits` resolved; 8 / 31 hypotheses genuinely falsified). Full machine-readable table is in `AMENDMENT_20261218_V2_POSTERIOR_AND_EIG.csv`.

| Experiment | Amendment 2 Status | Orig EIG | Am1 EIG | **Am2 EIG (bits)** | Bench Time | **Am2 EIG/min** | Key Domain Contributions |
|---|---|---:|---:|---:|---:|---:|---|
| **`E7_PAIR_TX2_RX2`** | **`ESSENTIAL_NEXT`** | 3.7215 | 2.9180 | **3.1807** | 2.5 min | **1.2723** | **#1 total EIG**: `OP_ID:1.7335`, `TIMING:0.5904`, `FREQ_TABLE:0.5436`, `ENCODING:0.1810`, `BIND:0.1324` |
| `E8_PAIR_TX3_RX3` | `ESSENTIAL_REMAINING` | 2.9996 | 2.6542 | 2.8674 | 2.5 min | 1.1470 | `OP_ID:1.7335`, `TIMING:0.5904`, `FREQ_TABLE:0.5436` |
| **`E9_CROSSPAIR_TX2_RX3`** | **`RESTORED_ESSENTIAL`** | 3.9504 | 0.6048 | **2.4094** | 3.5 min | **0.6884** | **Restored `3.98×`** (`OP_ID` EIG jumped **`34.5×`**: `0.0502 → 1.7335 bits`) |
| `E5_TX3_SOLO` | `ESSENTIAL_REMAINING` | 2.5402 | 2.5689 | 2.2188 | 1.5 min | 1.4792 | `BIND:0.9921`, `FREQ_TABLE:0.5436`, `TX_ID:0.4220`, `ENC:0.1810`, `SPLIT:0.0801` |
| `E6_TX2_RESTART` | `ESSENTIAL_REMAINING` | 1.4618 | 1.5127 | 1.5048 | 1.0 min | 1.5048 | `BIND:0.9921`, `TX_ID:0.5127` (highest EIG/min) |
| `E2_RX3_SOLO` | `ESSENTIAL_REMAINING` | 2.5250 | 0.8347 | 0.8276 | 1.5 min | 0.5517 | `RX_ID:0.5665`, `ENC:0.1810`, `SPLIT:0.0801` + **frozen `RX3` byte-6 checksum test** |
| `E10_HELDOUT_TX4_RX4` | `HELD_OUT_SEALED` | 4.1073 | 2.0618 | 1.7974 | 4.0 min | 0.4494 | Strictly sealed until `predictions_tx4_rx4.json` SHA-256 freeze |
| `E1_RX2_SOLO`, `E3_RX2_POWERCYCLE`, `E4_TX2_SOLO` | `SATISFIED` | — | — | 0.0000 | — | — | Completed by controlled isolation + re-attributed `rxtxbeacon.zip` |

### Why Stock Cross-Pairing Is Restored to High Value
Because `RX1 (63 E1 E7) != RX2 (78 25 AB)`, comparing `TX2` paired with two distinct physical receivers (`TX2 × RX2` and `TX2 × RX1` or `TX2 × RX3`) cleanly isolates **receiver-identity dependence** with `TX2` held fixed:
- Separates `H_OPID_BYTEWISE_ADD` (`f(TX, RX)`) from `H_OPID_TX_ONLY_DERIVED` (`f(TX)` / `TX + const 63E1E7`).
- Separates `H_FREQ_TX_DERIVED_TABLE` from `H_FREQ_PAIRING_OR_RX_TABLE` (note: `rxtxbeacon.zip` already showed `TX2` advertising `[51,54,76,80]` while paired with `RX1`, whereas `TX1` paired with the same `RX1` advertised `[52,55,77,81]`, falsifying pure `RX_ID`-only channel tables).
- Directly tests open stock cross-pairing (`H_BIND_OPEN_CROSSPAIR_VOLATILE` / `H_BIND_RETAINED_WITH_FALLBACK` vs `H_BIND_FACTORY_LOCKED`).

---

## 6. Frozen Predictions for Next Highest-Value Acquisition: `E7_PAIR_TX2_RX2`

Pairing **`TX2 (43 44 6B)`** with **solo-verified Aircraft B / `RX2 (78 25 AB)`**:

| Competing `OP_ID` Formula | Frozen Prediction for `TX2 × RX2` (`43446B`, `7825AB`) | Reference `TX2 × RX1` (`43446B`, `63E1E7`) |
|---|---|---|
| `bytewise_add_mod256` (`H_OPID_BYTEWISE_ADD`) | **`BB 69 16`** *(byte-2 carry `0x116` dropped)* | `A6 25 52` *(byte-1 & byte-2 carries)* |
| `tx_plus_const_63E1E7_mod256` (`H_OPID_TX_ONLY_DERIVED`) | **`A6 25 52`** *(NOW DISTINCT from `BB 69 16`!)* | `A6 25 52` |
| `carry24_big_endian` (`H_OPID_CARRY24_VARIANT`) | **`BB 6A 16`** *(byte-2 carry propagates to byte 1)* | `A7 26 52` |
| `carry24_little_endian` | `BB 69 16` *(ties `bytewise_add` on B; separated by `TX2×RX1` `A6 25 53`)* | `A6 25 53` |
| `bytewise_xor` | **`3B 61 C0`** | `20 A5 8C` |
| `tx_only_identity` | **`43 44 6B`** | `43 44 6B` |
| `rx_only_identity` | **`78 25 AB`** | `63 E1 E7` |
| `rx_only_unit1_constant` | **`85 C5 3D`** | `85 C5 3D` |

- **Additional tests inside `E7_PAIR_TX2_RX2`:** (a) whether `TX2` transitions its CH50 bind payload from `63 E1 E7` to `78 25 AB`; (b) whether primary operational packets appear on **CH51** (colliding with RX bind), **CH52**, or **CH54**; (c) whether `OP_CONTROL` bytes `pt[9:12]` remain `00 20 60` or vary.

---

## 7. Next Highest-Value Passive Acquisition (`E7_PAIR_TX2_RX2`, ~2.5 min)

### Operator Steps
1. Confirm **all propellers are physically removed** from Aircraft B (`RX2 = 78 25 AB`).
2. Confirm **ALL other devices are OFF**: Aircraft A (`RX1 = 63 E1 E7`), `TX1`, `TX3`, `RX3`, and sealed `TX4`/`RX4`.
3. Place **`TX2 (43 44 6B)`** and **Aircraft B (`RX2 = 78 25 AB`)** on the marked ~30 cm bench pad.
4. Power ON Aircraft B (`RX2`) first, then power ON `TX2`, and perform the normal stock bind/arming gesture (throttle up then down / wait for solid paired LED) so operational control packets are actively transmitting.
5. Run from `research/HOPDIAG_PROTOCOL_FINGERPRINT_DB/multi_device_discovery` (replace `COMx` and `path\to\mpm_bench_capture.py`):

```powershell
.\scripts\Invoke-MultiDeviceCapture.ps1 `
  -Port COMx `
  -CaptureToolPath "path\to\mpm_bench_capture.py" `
  -ExperimentId "E7_PAIR_TX2_RX2" `
  -Phase "Phase3_FactoryPairs" `
  -ActiveTx "TX2" `
  -ActiveRx "RX2" `
  -PairingContext "factory_pair" `
  -Channels @(
    @{ Channel = 50; Seconds = 15; NegativeControl = $false },
    @{ Channel = 51; Seconds = 20; NegativeControl = $false },
    @{ Channel = 52; Seconds = 12; NegativeControl = $false },
    @{ Channel = 54; Seconds = 12; NegativeControl = $false },
    @{ Channel = 49; Seconds = 8;  NegativeControl = $true  }
  ) `
  -OutputDir ".\bench_captures" `
  -PropellersRemoved
```

6. Power OFF Aircraft B (`RX2`) and `TX2`, then zip the `Phase3_FactoryPairs` capture folder and `capture_manifest.json` for verification.
