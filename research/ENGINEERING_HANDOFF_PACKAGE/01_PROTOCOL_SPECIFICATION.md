# 01 — Complete Protocol Specification

This specification consolidates all verified passive RF observations across three independent transmitter/receiver pairs (Units 1–3) through commit `ff96ed7f22a054e85844ae5efa4e57f60cfa0324`. Every parameter is explicitly tagged as `MEASURED`, `DERIVED`, `INFERRED`, or `UNRESOLVED`.

---

## 1. Physical Layer (PHY)

| Parameter | Value | Epistemic Status | Evidence / Notes |
|---|---|---|---|
| Band & Channel Grid | 2.4 GHz ISM, `f(CH) = 2400 + CH` MHz (`CH ∈ [0..83]`) | `MEASURED` | Verified on CH50 (2450 MHz), CH51 (2451 MHz), CH52 (2452 MHz) across Units 1–3. |
| Modulation & Bitrate | `250 kbps` 2-FSK / 2-GFSK | `MEASURED` | Decoded cleanly via `nrf250k` passive capture preset across >50,000 valid frames. |
| Preamble | At least 1 byte `0xAA` immediately preceding sync | `MEASURED` | Directly observed in 40-byte back-to-back captures and `sync aa 55` captures (`n = 5,958`). Exact total preamble length (>1B vs exactly 1B `0xAA`) is `INFERRED` / `UNRESOLVED`. |
| 5-Byte Sync / Address | `E6 E7 E7 E7 E7` (40 bits, MSB-first on air) | `MEASURED` / `DERIVED` | Observed verbatim in raw captures and mathematically required as the prefix of outer `CRC-16/CCITT`. |
| `cfcfcfcf` 1-Bit Shift Note | `sync=cfcfcfcf` locks 1 bit into coded byte 0 (`0x99`, MSB=`1`) | `DERIVED` | Prepending bit `1` and right-shifting 1 bit recovers exact 30-byte `E6 E7 E7 E7 E7`-aligned frames (verified on `E2_RX3_SOLO`, `322/323` valid, `321/321` exact 240-bit frames). |
| `373f3f3f` 5-Bit Early Note | `hdng-passive/1` sync `373f3f3f` triggers 5 bits early vs `E7E7E7E7` | `DERIVED` | Verified on `A017` (`165/165` 0-err), `A022`, and `A023` at exact bit offset `+5`. |
| Coded Payload Length | `30 bytes` (`240 bits`) after `SYNC_5B` | `MEASURED` | Total observed on-air frame: `1B AA + 5B SYNC + 30B coded = 36 bytes` (`1,152 µs` at 250 kbps). Bytes 30–33 after `E7` are PA-off noise (`MEASURED`). |
| Trellis Terminator / Flush Tail | `0 bytes` (no trailing zero flush bytes) | `MEASURED` / `DERIVED` | Stops cleanly at coded byte 29 (bit 239). Attempting to decode bytes 30–31 as a 16th FEC block yields random noise. |

---

## 2. Link-Layer Coding Pipeline

On transmit (`DERIVED`, bit-exact verified across all 14 reference vectors and >50,000 captured frames):

1. **13-Byte Plaintext Body (`pt[0..12]`):** Constructed per frame family (Section 4), including inner `CRC-16/MODBUS` on TX frames or byte-6 additive checksum on RX frames.
2. **Outer CRC-16/CCITT (`pt[13..14]`):** Compute `CRC-16/CCITT` (`poly=0x1021`, `init=0xFFFF`, `refin=False`, `refout=False`, `xorout=0x0000`) over the 18-byte sequence `E6 E7 E7 E7 E7 || pt[0..12]` and append big-endian to form the **15-byte plaintext** (`120 bits`).
3. **Convolutional FEC (`K=3`, rate 1/2):** Encode all 120 plaintext bits MSB-first with generator polynomials `(G0, G1) = (7, 5)` octal (`0b111`, `0b101`), shift register initialized to `0b00`, **0 terminator bytes**, producing `240 coded bits` (`30 bytes`).
4. **4×4 Bit-Matrix Interleaver:** Partition the 240 coded bits into `15 × 16-bit` blocks; transpose each 4×4 matrix (write row-major, read column-major).
5. **Bit-Reversed CC2500 PN9 Whitening:** XOR the 30 interleaved bytes with the 30-byte bit-reversed TI CC2500 PN9 sequence (`x^9 + x^5 + 1`, init `0x1FF`, each output byte bit-reversed):
   ```text
   FF 87 B8 59 B7 A1 CC 24 57 5E 4B 9C 0E E9 EA 50
   2A BE B4 1B B6 B0 5D F1 E6 9A E3 45 FD 2C
   ```
6. **Air Emission:** Prepend preamble (`0xAA`) and 5-byte sync (`E6 E7 E7 E7 E7`) ahead of the 30 whitened bytes.

*Critical Architectural Finding (`DERIVED`):* Whitening is applied **after** FEC and interleaving (the reverse of TI CC2500 hardware silicon), PN9 is bit-reversed bytewise, and there are zero trellis terminator bytes. See `08_HARDWARE_COMPATIBILITY_ASSESSMENT.md`.

---

## 3. Dual-CRC Architecture

| Integrity Field | Scope | Parameters | Placement | Applicable Families | Epistemic Status |
|---|---|---|---|---|---|
| **Outer `CRC-16/CCITT`** | `SYNC_5B || pt[0:13]` (18 bytes) | `poly=0x1021`, `init=0xFFFF`, no reflection, `xorout=0x0000` | `pt[13]` (MSB), `pt[14]` (LSB) | **ALL** (`BIND_TX`, `BIND_ACK_RX`, `OPERATIONAL_TX`) | `MEASURED` / `DERIVED` |
| **Inner `CRC-16/MODBUS`** | `pt[5:12]` (7 bytes) | `poly=0x8005` (reflected `0xA001`), `init=0xFFFF`, `refin=True`, `refout=True`, `xorout=0x0000` | `pt[1]` (MSB / HI), `pt[12]` (LSB / LO) | **TX frames only** (`BIND_TX_UNPAIRED`, `BIND_TX_PAIRED`, `OPERATIONAL_TX`) | `MEASURED` / `DERIVED` |
| **RX Byte-6 Checksum** | `pt[1:6]` (5 bytes) | `sum(pt[1:6]) & 0xFF` | `pt[6]` | **RX frames only** (`BIND_ACK_RX`) | `MEASURED` / `DERIVED` |

---

## 4. Plaintext Frame Layouts (15 Bytes: `pt[0..14]`)

### 4.1 `BIND_TX` (CH50 — 2450 MHz, `MEASURED`)

| Byte(s) | Field | Unpaired Example (`TX3`) | Paired Example (`TX1`) | Epistemic Status |
|---|---|---|---|---|
| `pt[0]` | Frame header / type | `0x20` | `0x20` | `MEASURED` (100% `0x20` across all observed TX/RX frames) |
| `pt[1]` | Inner `CRC-16/MODBUS` MSB | `0x5E` | `0x72` | `DERIVED` |
| `pt[2..4]` | 24-bit `TX_ID` | `1A FD 28` | `22 E4 56` | `MEASURED` (unique per TX across TX1/TX2/TX3; persistence across TX power cycle `UNRESOLVED` pending `E6`) |
| `pt[5..8]` | 4-channel operational hop table | `34 37 4D 51` (`[52,55,77,81]`) | `34 37 4D 51` (`[52,55,77,81]`) | `MEASURED` (`TX2`: `33 36 4C 50` = `[51,54,76,80]`) |
| `pt[9..11]` | Paired `RX_ID` or unpaired wildcard | `ED ED ED` (unpaired) | `63 E1 E7` (paired `RX1`) | `MEASURED` |
| `pt[12]` | Inner `CRC-16/MODBUS` LSB | `0x4B` | `0xAE` | `DERIVED` |
| `pt[13..14]` | Outer `CRC-16/CCITT` (BE) | `25 94` | `21 F6` | `DERIVED` |

### 4.2 `BIND_ACK_RX` (CH51 — 2451 MHz, `MEASURED`)

| Byte(s) | Field | Example (`RX3`, Blind PASS) | Epistemic Status |
|---|---|---|---|
| `pt[0]` | Frame header | `0x20` | `MEASURED` |
| `pt[1..2]` | RX beacon marker | `CA DE` | `MEASURED` (invariant across `RX1`, `RX2`, `RX3`) |
| `pt[3..5]` | 24-bit `RX_ID` | `FD B4 51` | `MEASURED` (unique and power-cycle persistent on `RX1`, `RX2`; solo-verified on `RX3`) |
| `pt[6]` | Additive checksum | `0xAA` (`sum(pt[1:6]) & 0xFF`) | `DERIVED` / `MEASURED` (3/3 RX units; prospectively validated on `RX3`) |
| `pt[7..12]` | Zero padding | `00 00 00 00 00 00` | `MEASURED` (no inner MODBUS CRC) |
| `pt[13..14]` | Outer `CRC-16/CCITT` (BE) | `98 26` | `DERIVED` / `MEASURED` |

### 4.3 `OPERATIONAL_TX` (Observed Primary CH52 — 2452 MHz, `MEASURED`)

| Byte(s) | Field | Example (`TX1` Full Throttle Left) | Epistemic Status |
|---|---|---|---|
| `pt[0]` | Frame header | `0x20` | `MEASURED` (`35,833/35,833` = 100%) |
| `pt[1]` | Inner `CRC-16/MODBUS` MSB | `0x2D` | `DERIVED` |
| `pt[2..4]` | 24-bit `OP_ID` | `85 C5 3D` | `DERIVED` / `MEASURED` (`(TX_ID + RX_ID) & 0xFF` bytewise) |
| `pt[5]` | Throttle (`0..255`; rest `0..4`) | `0xFD` (`253`) | `MEASURED` (142 distinct values `0..255` on Unit 1; `0x04` rest vs `0x59` half-throttle on Unit 3) |
| `pt[6..7]` | Unused centered axes | `80 80` | `MEASURED` (`35,833/35,833` on Unit 1; `77/77` on Unit 3; exact role on >2-ch variants `INFERRED`/`UNRESOLVED`) |
| `pt[8]` | Steering / differential thrust (`11..248`, center `0x80=128`) | `0x0F` (`15`, full left) | `MEASURED` |
| `pt[9..11]` | Trim / rate / switch / aux flags | `00 20 60` (default `98.90%`) | `MEASURED` partial / `UNRESOLVED` complete bit map (`00 20 A0` rate/mode toggle and `00 1F 60` trim step observed on Unit 1; full switch/gyro/trim mapping requires dedicated single-control captures) |
| `pt[12]` | Inner `CRC-16/MODBUS` LSB | `0x33` | `DERIVED` |
| `pt[13..14]` | Outer `CRC-16/CCITT` (BE) | `E8 ED` | `DERIVED` |

**Duplicate Tail Transmission (`MEASURED`):** Operational TX captures on `A022` (3/3 valid frames) and `A023` (24/74 valid frames) exhibit an identical duplicate frame beginning `+329 bits` (`1,316 µs` at 250 kbps) after the first frame; Unit 1 back-to-back captures show ~36 bytes (`~1,152 µs`) start-to-start with a ~4-byte PA-off gap.

---

## 5. Split-Frequency Bind & Hop-Table Architecture

- **Split-Frequency Bind (`MEASURED` — posterior `P = 0.9996`):** Across all three independent pairs, transmitters beacon on **CH50 (2450 MHz)** while receivers beacon on **CH51 (2451 MHz)**.
- **Observed Operational Hop Tables (`MEASURED`):**
  - `TX1` (`22 E4 56`): `[52, 55, 77, 81]` (offsets `[+0, +3, +25, +29]`)
  - `TX2` (`43 44 6B`): `[51, 54, 76, 80]` (offsets `[+0, +3, +25, +29]`)
  - `TX3` (`1A FD 28`): `[52, 55, 77, 81]` (offsets `[+0, +3, +25, +29]`)

---

## 6. Confirmed vs. Inferred vs. Unresolved Field Boundary

| Aspect | Status | Summary |
|---|---|---|
| PHY bitrate, sync `E6E7E7E7E7`, 30B coded frame, 0 terminator | **Confirmed (`MEASURED`/`DERIVED`)** | Bit-exact across Units 1–3 (>50,000 frames). |
| `K=3 (7,5)` FEC + `4×4` interleaver + bit-reversed PN9 + dual CRC | **Confirmed (`DERIVED`)** | 100% roundtrip equivalence across all 14 reference vectors. |
| `OP_ID` bytewise mod-256 sum & RX `pt[6]` additive checksum | **Confirmed (`DERIVED`/`MEASURED`)** | Prospectively blind-validated on `RX3` (`6/6 PASS`, `240/240` bits). |
| Split bind `CH50 TX / CH51 RX` & hop offsets `[+0,+3,+25,+29]` | **Confirmed (`MEASURED`)** | Observed on 3/3 independent units. |
| Preamble length > 1 byte (`0xAA` vs `0xAA 0xAA`) | **`INFERRED` / `UNRESOLVED`** | At least 1 clean `0xAA` byte confirmed; earlier bits ramp up during PA turn-on. |
| Base-channel formula (`52` vs `51`) | **`UNRESOLVED`** | `TX1`/`TX3` use base `52`; `TX2` uses base `51`. No formula verified yet. |
| `TX2` CH51 operational vs RX bind collision | **`UNRESOLVED`** | `TX2` advertises `CH0 = 51`, which collides with RX bind CH51; tested by `E7_PAIR_TX2_RX2`. |
| Operational hop visit order & multi-channel dwell | **`UNRESOLVED`** | Primary CH52 verified; CH55/77/81 detections in single-dongle sweeps had `102.4 ms` gating. |
| Full bit-level map of `pt[9..11]` (switches, trims, gyro/stabilizer) | **`UNRESOLVED`** | Only default `00 20 60`, `00 20 A0`, and `00 1F 60` observed so far. |
| `TX_ID` persistence across power cycles & solo-TX boot state | **`UNRESOLVED`** | Highest-value open experiment (`E6_TX2_RESTART`, `EIG = 1.2259 bits`). |
