# Preregistration Amendment 3: TX3 Operational Verification (`17 B1 79`), Frozen RX3 Predictions (`FD B4 51`), and Recomputed Conditional EIG

- **Amendment ID:** `AMENDMENT_20261218_TX3_OPID_AND_FROZEN_RX3`
- **Timestamp (UTC):** `2026-12-18T21:05:00Z` (`2026-12-18 16:05 EST / UTC-5`)
- **Preserved Prior Records (byte-for-byte untouched):**
  - Original preregistration (`10865f63`)
  - Amendment 1 (`AMENDMENT_20261218_TX2_RX2_BEACON.md`, `18c36f53`)
  - Amendment 2 (`AMENDMENT_20261218_RX_ISOLATION_AND_CHECKSUM.md`, `530e5a1f`)
  - `validation/implementation_test_vectors.json` (`SHA-256 f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d`)
- **Held-Out Seals:**
  - `RX3` solo beacon capture: **NOT INSPECTED** (predictions cryptographically frozen below prior to any `RX3` inspection; `prediction_bundle_sha256 = 9902f33b593209fa49bfba7d228eb579fc31300d9b8c94597cb52c5d677bf0a1`)
  - `TX4 / RX4` held-out fourth set: **STRICTLY SEALED** (not inspected; predictions not yet frozen)

---

## 1. Archive Inventory & Independent Verification (`MEASURED`)

Source archive (`hdng-passive/1` receive-only run):
- **Archive size:** `176,598` bytes (`SHA-256: cd3a077a39ce010276ce7aad87eb4181ea5f4d5f2b7b20bfc8c767edc5168c29`)
- **Entries:** `5` (`report.html`, `report.json`, `report.md`, `result.json`, `transcript_dongle0.log` `469,099` bytes); **0 nested ZIPs**, **0 duplicate entries**.

### Why `hdng-passive/1` Generic Framing Reported `UNRESOLVED`
`hdng-passive/1` locked onto 32-bit sync `373F3F3F`, which is **5 bits early** relative to the true CC2500 sync word `E6 E7 E7 E7 E7`. Because CC2500 TI PN9 whitening, 4x4 interleaving, and K=3 `(7,5)` FEC are not bit-shift invariant, generic byte-aligned framing checks failed. Extracting the 240-bit (30-byte) coded block starting at **bit offset 5** after `373F3F3F` and decoding through our verified `decode_cc2500_fec_interleaved(..., sync_prefix=E6E7E7E7E7)` pipeline recovers exact dual-CRC-valid plaintexts:

| Acquisition | Phase | CH | `@raw` | Outer CCITT Valid | 0-Err / Vit | Inner MODBUS OK | Bit Off | Valid RSSI (med dBm) | Decoded 15-Byte Plaintext | Frame Family |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `A010` | `tx_on` | 50 | 139 | 139/139 bit-exact* | - | - | 39 | -34 | `205E1AFD2834374D51EDEDED4B2594` | `BIND_UNPAIRED` |
| `A017` | `tx_on` | 50 | 165 | **165 (100.00%)** | 165 / 0 | **165** | 5 | -34 | `205E1AFD2834374D51EDEDED4B2594` | `BIND_UNPAIRED` |
| `A022` | `link_rest` | 52 | 799 | **3 (0.38%)** | 3 / 0 | **3** | 5 | -26 | `20F617B179048080800020607050C7` | `OP_CONTROL` |
| `A023` | `link_throttle_half` | 52 | 744 | **74 (9.95%)** | 70 / 4 | **74** | 5 | -62 | `203317B17959808080002060FCE483` | `OP_CONTROL` |

*(\* `A010` used `rxraw 32 75` after `sync aa 55`, capturing 217 of the 240 coded bits; 139/139 frames match the exact encoded bit sequence of `A017`'s `TX3` frame with `min dt = 5,319 us`.)*

### Diagnosis of Non-Decoded Lines in `A022` / `A023` (`DERIVED`)
- Valid on-channel frames in `A022` and `A023` exhibit balanced 1-bit density (`0.512` / `0.533`), pass both outer `CRC-16/CCITT` and inner `CRC-16/MODBUS`, and show exact back-to-back duplicate tails (`E7E7E7E7`) inside the 64-byte capture at **`+329 bits = 1,316 us`** (3/3 in `A022`, 24/74 in `A023`; compare Unit 1 `1,312 us`, `+3,049 ppm`).
- The non-decoded lines (`796` in `A022`, `670` in `A023`, including `258` / `241` at `>= -55 dBm`) are heavily DC-biased (`median 1-bit fraction = 0.362-0.375`) triggers on the loose `373F3F3F` sync at `~5,000 / 10,033 us` multiples — classic off-channel / `nrf250k`-deviation demodulator bleed-through.

---

## 2. Verified TX3 Operational Structure & Cross-Unit Comparison (`MEASURED` / `DERIVED`)

This independent raw-capture decode confirms the reported offline recovery (`commit bb651fd`):
- **`TX3_ID`:** **`1A FD 28`** (`MEASURED`, 165/165 0-err in `A017` + 139/139 bit-exact in `A010`)
- **`TX3` Advertised Hop Table:** **`[52, 55, 77, 81]`** (`ch0 + [0, 3, 25, 29]`, 3/3 TX exact)
- **`TX3` Solo Boot State (`tx_on`, RX OFF):** **`BIND_UNPAIRED` (`ED ED ED`)** (`MEASURED`)
- **`TX3` Operational ID (`OP_ID`):** **`17 B1 79`** (`MEASURED`, 3/3 0-err in `A022` + 74/74 in `A023`)
- **Primary Operational Channel (`A020` `tx_off` vs `A021` `link_rest` RSSI scan):** `CH52` jumped from `1/2121 (-44 dBm)` to **`734/2125 (-21 dBm)`** (strongest channel, matching `ch[0] = 52`; `CH51` adjacent bleed `478/2126, -32 dBm`; `CH55/77/81` quiet). Confirms `ch[0]` as primary operational channel on `N = 2` independent pairs (`TX1`, `TX3`).
- **Operational Control Payload (`pt[5:12]`):**
  - `A022` (`link_rest`): `04 80 80 80 00 20 60` (`throttle = 0x04`, centered sticks `80 80 80`, `pt[9:12] = 00 20 60`)
  - `A023` (`link_throttle_half`): `59 80 80 80 00 20 60` (`throttle = 0x59` = 89, centered sticks `80 80 80`, **`pt[9:12] = 00 20 60` UNCHANGED**)
  - **`pt[9:12] = 00 20 60` is now confirmed invariant across both Unit 1 and Unit 3 AND across throttle rest vs half-throttle** (`MEASURED`).
- **Timing & Generalized Rayleigh Periodicity (`A023`, 20-500 ms scan):**
  - Duplicate-pair spacing: **`1,316 us`** (`+3,049 ppm` vs Unit 1 `1,312 us`).
  - Generalized `20-500 ms` Rayleigh scan on 74 valid `A023` frames: **`R_max = 0.8296` at `T = 102.400 ms`** (`R102.4 = 0.8296`), `min dt = 5,036 us`.
- **Cross-check against known isolated aircraft:** Neither `RX1 (63 E1 E7)` nor `RX2 (78 25 AB)` produces `17 B1 79` with `TX3 (1A FD 28)` under bytewise addition (`7D DE 0F`, `92 22 D3`) or XOR (`79 1C CF`, `62 D8 83`). Direct `OP_ID == TX_ID` (`1A FD 28 != 17 B1 79`) and Unit-1 constant (`85 C5 3D != 17 B1 79`) are **FALSIFIED**.

---

## 3. Cryptographically Frozen `RX3` Predictions (Frozen Prior to Any `RX3` Inspection)

- **Canonical Bundle SHA-256:** `9902f33b593209fa49bfba7d228eb579fc31300d9b8c94597cb52c5d677bf0a1`
- **Bytewise wrap structure for `TX3 (1A FD 28) + RX3 (FD B4 51)`:**
  - Byte 0: `0x1A + 0xFD = 0x117` -> `0x17` (**carry = 1**)
  - Byte 1: `0xFD + 0xB4 = 0x1B1` -> `0xB1` (**carry = 1**)
  - Byte 2: `0x28 + 0x51 = 0x079` -> `0x79` (carry = 0)
  Because **two** bytes wrap across 256, `RX3_ID` cleanly separates `bytewise_add_mod256` from both 24-bit carry variants.

| Competing `OP_ID` Model | Frozen `RX3_ID` | Conditional `pt[6]` (`sum(pt[1:6]) & 0xFF`) | Outer CCITT | Frozen 15-Byte `BIND_ACK_RX` Plaintext | Frozen 30-Byte E7-Aligned Coded Air Frame |
|---|---|---|---|---|---|
| **`bytewise_add_mod256` (Primary)** | **`FD B4 51`** | **`0xAA`** | `0x9826` | `20CADEFDB451AA0000000000009826` | `99C71625A188AD4C4D432B27069162502ABEB41BB6B05DF1E69A3C839A4F` |
| `carry24_big_endian` | `FC B4 51` | `0xA9` | `0x2FE1` | `20CADEFCB451A90000000000002FE1` | `99C71625A188AD5DCDCB2B2717906AD82ABEB41BB6B05DF1E69AB7171FB9` |
| `carry24_little_endian` | `FD B3 50` | `0xA8` | `0x0EBD` | `20CADEFDB350A80000000000000EBD` | `99C71625A188AD4C4C7123BE9709EA502ABEB41BB6B05DF1E69AD146DC88` |
| `bytewise_xor` | `0D 4C 51` | `0x52` | `0x2230` | `20CADE0D4C51520000000000002230` | `99C71625A1886726B4092B27FFDB62502ABEB41BB6B05DF1E69A9415330A` |
| `rx_only_identity` | `17 B1 79` | `0xE9` | `0xB4D4` | `20CADE17B179E9000000000000B4D4` | `99C71625A1886570D561FECF575C6AD82ABEB41BB6B05DF1E69A79D04135` |

*(Conditional byte-6 arithmetic for primary `FD B4 51`: `(0xCA + 0xDE + 0xFD + 0xB4 + 0x51) & 0xFF = 0x2AA & 0xFF = 0xAA`, `0.39%` false-positive rate against arbitrary checksum/LUT competitors.)*

---

## 4. Updated Conditional Posteriors & Experiment Priorities (`AMENDMENT_20261218_V3_POSTERIOR_AND_EIG.csv`)

- **Campaign entropy:** **`11.3148 -> 4.5021 bits`** (**`6.8127 bits` resolved**, 60.2% of original preregistered uncertainty).
- **Newly `SATISFIED` (0.0000 bits, no duplicate acquisition):** **`E5_TX3_SOLO`** and **`E8_PAIR_TX3_RX3`** (joining `E1_RX2_SOLO`, `E3_RX2_POWERCYCLE`, and `E4_TX2_SOLO`).
- **New #1 Priority by `EIG/min`: `E2_RX3_SOLO`** (**`2.0482 bits`** in `1.5 min` = **`1.3655 bits/min`** — up from `0.5517 bits/min` in Amendment 2). Because `TX3 = 1A FD 28` and `OP_ID = 17 B1 79` are already verified, a single 1.5-minute solo capture of `RX3` on `CH51` simultaneously resolves `OP_ID` (`1.3849 bits` across the 5 frozen predictions above), `RX_ID` (`0.5665 bits`), `ENCODING` (`0.0760 bits`), `SPLIT_BIND` (`0.0208 bits`), **and** tests the frozen byte-6 additive checksum (`0xAA`) and 30-byte coded air frame.
- **#2 Priority (highest raw total EIG):** `E7_PAIR_TX2_RX2` (`2.3461 bits` in `2.5 min`, `0.9384 bits/min`), which remains essential next after `E2_RX3_SOLO` to resolve `TX2`'s `CH51` operational vs bind-channel collision and confirm `OP_ID = BB 69 16` on `TX2 x RX2 (78 25 AB)`.
- **Held-out `E10_HELDOUT_TX4_RX4`:** Remains strictly sealed until `E2_RX3_SOLO` and `E7_PAIR_TX2_RX2` complete and `predictions_tx4_rx4.json` is committed with SHA-256.

---

## 5. Single Next Highest-Value Passive Acquisition (`E2_RX3_SOLO`, ~1.5 min)

### Operator Instructions
1. Confirm **all propellers are physically removed** from **Aircraft C (`RX3`, the aircraft that bound to `TX3 = 1A FD 28`)**.
2. Confirm **ALL other devices are OFF**: `TX1`, `RX1` (Aircraft A), `TX2`, `RX2` (Aircraft B), `TX3`, and sealed `TX4`/`RX4`.
3. Place Aircraft C (`RX3`) on the marked ~30 cm bench pad.
4. Power **ON Aircraft C (`RX3`) alone** (with `TX3` **OFF**) so it emits autonomous `BIND_ACK_RX` beacons on `CH51` (the `CH49` negative control confirms quiet baseline).
5. Run from `research/HOPDIAG_PROTOCOL_FINGERPRINT_DB/multi_device_discovery` (replace `COMx` and `path\to\mpm_bench_capture.py`):

```powershell
.\scripts\Invoke-MultiDeviceCapture.ps1 `
  -Port COMx `
  -CaptureToolPath "path\to\mpm_bench_capture.py" `
  -ExperimentId "E2_RX3_SOLO" `
  -Phase "Phase1_RxIsolation" `
  -ActiveTx "NONE" `
  -ActiveRx "RX3" `
  -PairingContext "rx_solo_isolation" `
  -Channels @(
    @{ Channel = 51; Seconds = 20; NegativeControl = $false },
    @{ Channel = 50; Seconds = 10; NegativeControl = $false },
    @{ Channel = 49; Seconds = 8;  NegativeControl = $true  }
  ) `
  -OutputDir ".\bench_captures" `
  -PropellersRemoved
```

6. Power OFF Aircraft C (`RX3`) when done and zip `Phase1_RxIsolation` plus `capture_manifest.json` for blind scoring against frozen SHA-256 `9902f33b593209fa49bfba7d228eb579fc31300d9b8c94597cb52c5d677bf0a1`.
