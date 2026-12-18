# E2_RX3_SOLO Blind Scoring Report & Amendment 4

- **Timestamp:** `2026-12-18 16:20 EST` (`2026-12-18T21:20:00Z`)
- **Amendment ID:** `AMENDMENT_20261218_E2_RX3_SOLO_BLIND_SCORING`
- **Supersedes Next-Experiment Priority Of:** `AMENDMENT_20261218_TX3_OPID_AND_FROZEN_RX3` (`4f392f92d61016d91fb866ace8caf12dab0f002c`)
- **Preservation Guarantee:** Original preregistration (`10865f63`), Amendment 1 (`18c36f53`), Amendment 2 (`530e5a1f`), Amendment 3 (`4f392f92`), `validation/tx3_opid_and_frozen_rx3_prediction.json`, and `validation/implementation_test_vectors.json` (`f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d`) remain **100% byte-for-byte untouched**.
- **Held-Out Status:** `TX4`/`RX4` remains **strictly uninspected and sealed**.

---

## 1. Headline Blind-Scoring Result: **PASS (6 / 6 Criteria, 240 / 240 Coded Bits Exact)**

Before decoding the solo `RX3` capture log, the canonical SHA-256 of `frozen_rx3_prediction_bundle` inside `validation/tx3_opid_and_frozen_rx3_prediction.json` (committed at `4f392f92d61016d91fb866ace8caf12dab0f002c`) was independently verified to equal:

`9902f33b593209fa49bfba7d228eb579fc31300d9b8c94597cb52c5d677bf0a1` (**MATCH**)

| Criterion | Frozen Prediction (`bytewise_add_mod256`) | Observed (`E2_RX3_SOLO`, CH51) | Label | Result |
|---|---|---|---|---|
| **`RX3_ID` (`pt[3:6]`)** | `FD B4 51` | **`FD B4 51`** (`322 / 322` valid) | `MEASURED` | **PASS** |
| **Byte-6 Checksum (`pt[6]`)** | `0xAA` | **`0xAA`** | `MEASURED` | **PASS** |
| **Byte-6 Formula (`sum(pt[1:6]) & 0xFF`)** | `0xAA` (`(0xA8+0xFD+0xB4+0x51)&0xFF`) | **`0xAA`** (`3 / 3` RX exact) | `DERIVED` | **PASS** |
| **Outer `CRC-16/CCITT` (`pt[13:15]`)** | `0x9826` | **`0x9826`** | `MEASURED` | **PASS** |
| **15-Byte Plaintext** | `20CADEFDB451AA0000000000009826` | **`20CADEFDB451AA0000000000009826`** | `MEASURED` | **PASS** |
| **30-Byte E7-Aligned Coded Air Frame** | `99C71625A188AD4C4D432B27069162502ABEB41BB6B05DF1E69A3C839A4F` | **Bit-exact (`321 / 323` zero-error)** | `MEASURED` | **PASS** |

### Competing Model Scorecard (All 4 Alternatives Falsified)

| Competing Model | Frozen `RX3_ID` | Frozen `pt[6]` | Frozen Outer CCITT | Result |
|---|---|---|---|---|
| **`bytewise_add_mod256` (Primary)** | **`FD B4 51`** | **`0xAA`** | **`0x9826`** | **PASS** |
| `carry24_big_endian` | `FC B4 51` | `0xA9` | `0x2FE1` | **FAIL (FALSIFIED)** |
| `carry24_little_endian` | `FD B3 50` | `0xA8` | `0x0EBD` | **FAIL (FALSIFIED)** |
| `bytewise_xor` | `0D 4C 51` | `0x52` | `0x2230` | **FAIL (FALSIFIED)** |
| `rx_only_identity` | `17 B1 79` | `0xE9` | `0xB4D4` | **FAIL (FALSIFIED)** |

- **Statistical significance (`DERIVED`):** Matching a blind-predicted 24-bit `RX_ID` by chance has probability $2^{-24} \approx 5.96 \times 10^{-8}$; jointly matching the 24-bit `RX_ID` plus the 8-bit byte-6 checksum has probability $2^{-32} \approx 2.33 \times 10^{-10}$.
- **Carry-free confirmation (`DERIVED`):** Because `TX3 (1A FD 28) + RX3 (FD B4 51)` wraps in **both** byte 0 (`0x1A + 0xFD = 0x117 -> 0x17`) and byte 1 (`0xFD + 0xB4 = 0x1B1 -> 0xB1`) with carry discarded, `E2_RX3_SOLO` definitively proves **independent bytewise addition modulo 256** (`OP_ID[i] = (TX_ID[i] + RX_ID[i]) & 0xFF`) and falsifies 24-bit big-endian carry, 24-bit little-endian carry, bytewise XOR, RX-only, TX-only, and random-per-bind hypotheses.

---

## 2. Independent Decode, RSSI & Timing Analysis (`MEASURED` / `DERIVED`)

- **Capture metadata (`MEASURED`):** `50,588` bytes (UTF-8 SHA-256 `f7dfb3f3c3de817a80dfff24b5c3d3fa159c6e71dfaff0a6193d16265dd8e9d7`), CH51 (`2451 MHz`), `nrf250k`, `rxraw 40 75`, `sync cfcfcfcf`.
- **Pre-power-on quiet baseline (`MEASURED`):** `11.543 s` with **0 packets** (`21:15:55.312Z` to `21:16:06.856Z`) prior to Aircraft C (`RX3`) power-on.
- **Sync alignment (`DERIVED`):** `sync cfcfcfcf` locks 1 bit into the `E6E7E7E7E7`-aligned payload (the trailing `1` bit of `0xCF` is the MSB of coded byte 0, `0x99`); prepending `1` and right-shifting 1 bit recovers the exact 30-byte `E7`-aligned coded frame.
- **Packet decode counts (`MEASURED`):**
  - Total `@raw` frames: **`323`** (`3.479 s` active span)
  - Outer-CRC-valid: **`322 / 323` (`99.69%`)** — **`321`** zero-Viterbi-error + **`1`** Viterbi-recovered (1 bit error at `-62 dBm`)
  - Invalid: **`1`** (packet #45 at `-57 dBm`, 22 Viterbi errors: first 10 coded bytes match `RX3` identically before a mid-frame RF fade)
  - Inner `CRC-16/MODBUS` valid: **`0`** (expected for `RX_BIND_ACK`)
  - Duplicate tails: **`0`** (expected for `RX_BIND_ACK`)
- **RSSI (`MEASURED`):** `min -68`, `p10 -63.0`, `median -38.5`, `p90 -28.0`, `max -27 dBm` (ramped from `-63 dBm` at power-on to `-29..-27 dBm` on bench pad).

### Cross-Aircraft Beacon Timing & Oscillator Scaling (`MEASURED` / `DERIVED`)

| Aircraft / RX_ID (`b6`) | Short `Δt` (med) | Silent Gap (med) | 17-Slot Superframe (med) | Burst-Start `R` | `R(102.4 ms)` | ppm vs Aircraft A | ppm vs Aircraft B |
|---|---:|---:|---:|---:|---:|---:|---:|
| Aircraft A / `63E1E7` (`D3`) | `6,389.0 µs` | `38,815.0 µs` | `109,718.0 µs` | `0.987` | `0.031` | `0 ppm` | `+783 .. +825 ppm` |
| Aircraft B / `7825AB` (`F0`) | `6,384.0 µs` | `38,783.0 µs` | `109,634.5 µs` | `0.992` | `0.021` | `-783 .. -825 ppm` | `0 ppm` |
| **Aircraft C / `FDB451` (`AA`)** | **`6,410.5 µs`** (`n=246`) | **`39,008.0 µs`** (`n=31`) | **`110,154.0 µs`** (`n=28`) | **`0.9201`** | **`0.0218`** | **`+3,365` / `+4,972` / `+3,974` ppm** | **`+4,151` / `+5,802` / `+4,738` ppm** |

- **Generalized `20–500 ms` Rayleigh scan (`MEASURED`):** `R_max = 0.3673` at `T_max = 110.294 ms` (matching the `110.15 ms` 17-slot superframe); `R(102.4 ms) = 0.0218` (no `102.4 ms` periodic gating on RX beacons).
- **Uniform oscillator tolerance (`DERIVED`):** Aircraft C scales uniformly `+3,365 .. +4,972 ppm` (`~+0.40%`) above Aircraft A across slot, gap, and superframe — consistent with normal ceramic/RC resonator tolerance across three identical-firmware receivers.

---

## 3. Recomputed Conditional Posteriors & EIG (Amendment 4)

Recomputed from original `COMPETING_HYPOTHESES.csv` priors plus all verified Units 1–3 evidence (full table in `AMENDMENT_20261218_V4_POSTERIOR_AND_EIG.csv`):

- **Total protocol entropy:** `11.3148 bits` -> **`2.3782 bits`** (**`79.0%` resolved**; **`12 / 31`** hypotheses falsified).
- **Key domain posteriors:**
  - `OP_ID`: **`H_OPID_BYTEWISE_ADD = 0.998638`** (`H = 0.0149 bits`; 4 competing `OP_ID` models newly falsified).
  - `RX_ID`: **`H_RXID_UNIQUE_STABLE = 0.955882`** (`H = 0.2609 bits`).
  - `SPLIT_BIND`: **`H_SPLIT_UNIVERSAL_50_51 = 0.999600`** (`H = 0.0051 bits`).
  - `ENCODING`: **`H_ENC_UNIVERSAL_CC2500_DUALCRC = 0.996264`** (`H = 0.0355 bits`).
  - `BIND_BEHAVIOR` (`H = 0.8034 bits`), `TX_ID` (`H = 0.7096 bits`), and `FREQ_TABLE` (`H = 0.3985 bits`) now hold **80.4%** of all remaining protocol uncertainty.

| Rank | Experiment | Status | Bench Time | Cond. EIG (`bits`) | `EIG / min` | Primary Remaining Question |
|---:|---|---|---:|---:|---:|---|
| **1** | **`E6_TX2_RESTART`** | **`ESSENTIAL_NEXT`** | **`1.0 min`** | **`1.2259`** | **`1.2259`** | `TX2` ID persistence across power cycles (`0.5339 bits`) + solo-TX boot state `EDEDED` vs retained `63E1E7` (`0.6920 bits`) |
| 2 | `E7_PAIR_TX2_RX2` | `ESSENTIAL_REMAINING` | `2.5 min` | `0.7791` | `0.3116` | `TX2` `CH51` bind/op collision (`0.3985 bits`), 3rd pair `OP_ID = BB6916`, `TX2` re-pairing `63E1E7 -> 7825AB` |
| 3 | `E9_CROSSPAIR_TX2_RX3` | `ESSENTIAL_REMAINING` | `3.5 min` | `0.7324` | `0.2093` | Non-factory cross-pair (`TX2 + RX3 -> OP_ID = 40F8BC`), factory-lock & channel/timing invariance |
| 4 | `E10_HELDOUT_TX4_RX4` | `HELD_OUT_SEALED` | `4.0 min` | `0.4540` | `0.1135` | Strictly sealed until `E6`/`E7` complete and `predictions_tx4_rx4.json` is frozen with SHA-256 |

---

## 4. Single Next Highest-Value Passive Acquisition: `E6_TX2_RESTART` (~1.0 min)

Because `E2_RX3_SOLO` collapsed `OP_ID` uncertainty from `1.5323 bits` to `0.0149 bits`, **`E6_TX2_RESTART`** is now #1 by **both raw EIG (`1.2259 bits`) and `EIG/min` (`1.2259 bits/min`)** — resolving over half of all remaining uncertainty in a 60-second solo-TX capture:

1. Confirm **ALL aircraft/receivers (`RX1`, `RX2`, `RX3`, sealed `RX4`) and all other transmitters (`TX1`, `TX3`, sealed `TX4`) are OFF**.
2. Place **`TX2 (43 44 6B)`** alone on the ~30 cm bench pad.
3. Power **ON `TX2`** (do not bind), start the capture below, and **power-cycle `TX2` OFF for 5 s and back ON** midway through the 20 s CH50 window.
4. Run from `research/HOPDIAG_PROTOCOL_FINGERPRINT_DB/multi_device_discovery` (replace `COMx` and `path\to\mpm_bench_capture.py`):

```powershell
.\scripts\Invoke-MultiDeviceCapture.ps1 `
  -Port COMx `
  -CaptureToolPath "path\to\mpm_bench_capture.py" `
  -ExperimentId "E6_TX2_RESTART" `
  -Phase "Phase2_SoloTxRestart" `
  -ActiveTx "TX2" `
  -ActiveRx "NONE" `
  -PairingContext "tx_solo_powercycle" `
  -Channels @(
    @{ Channel = 50; Seconds = 20; NegativeControl = $false },
    @{ Channel = 49; Seconds = 8;  NegativeControl = $true  }
  ) `
  -OutputDir ".\bench_captures" `
  -PropellersRemoved
```

5. Power OFF `TX2`, zip `Phase2_SoloTxRestart` + `capture_manifest.json`, and attach for verification. *(Immediately after `E6_TX2_RESTART`, `E7_PAIR_TX2_RX2` will resolve `TX2`'s `CH51` operational-channel collision and confirm `OP_ID = BB 69 16` on `TX2 + RX2`.)*
