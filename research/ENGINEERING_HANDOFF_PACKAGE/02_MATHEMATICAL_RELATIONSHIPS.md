# 02 — Verified Mathematical Relationships

Every mathematical relationship below has been verified programmatically by `codec/reference_codec.py` and `tests/test_handoff_codec_and_vectors.py` against raw bench captures from Units 1–3.

---

## 1. Operational ID Derivation (`DERIVED` / `MEASURED`, `P = 0.998638`)

For any paired transmitter (`TX_ID = [t0, t1, t2]`) and receiver (`RX_ID = [r0, r1, r2]`), the 3-byte operational identifier `OP_ID = [o0, o1, o2]` placed in `pt[2..4]` of `OPERATIONAL_TX` frames obeys **bytewise modulo-256 addition with carry discarded**:

```text
OP_ID[i] = (TX_ID[i] + RX_ID[i]) & 0xFF,   for i in {0, 1, 2}
```

Equivalently, given `TX_ID` and `OP_ID`, the paired `RX_ID` is uniquely inverted by:

```text
RX_ID[i] = (OP_ID[i] - TX_ID[i]) & 0xFF,   for i in {0, 1, 2}
```

### Verified Wrap-Around Proof Across Independent Pairs (`MEASURED`)

| Pair | `TX_ID` | `RX_ID` | Byte 0 Sum (mod 256) | Byte 1 Sum (mod 256) | Byte 2 Sum (mod 256) | Verified `OP_ID` | Carries Discarded |
|---|---|---|---|---|---|---|---|
| **Unit 1 (`TX1 + RX1`)** | `22 E4 56` | `63 E1 E7` | `0x22+0x63 = 0x85` | `0xE4+0xE1 = 0x1C5 -> 0xC5` | `0x56+0xE7 = 0x13D -> 0x3D` | **`85 C5 3D`** | Bytes 1, 2 |
| **Unit 3 (`TX3 + RX3`)** | `1A FD 28` | `FD B4 51` | `0x1A+0xFD = 0x117 -> 0x17` | `0xFD+0xB4 = 0x1B1 -> 0xB1` | `0x28+0x51 = 0x79` | **`17 B1 79`** | **Bytes 0, 1** |

### Falsified Competing `OP_ID` Models (`DERIVED` — Blind-Scored on `E2_RX3_SOLO`)

Prior to capturing `RX3` solo, five competing models produced distinct frozen predictions for `RX3_ID` from `TX3 = 1A FD 28` and `OP_ID = 17 B1 79`:

| Competing Model | Predicted `RX3_ID` | Predicted `pt[6]` | Predicted Outer CCITT | Blind `E2_RX3_SOLO` Result |
|---|---|---|---|---|
| **`bytewise_add_mod256`** | **`FD B4 51`** | **`0xAA`** | **`0x9826`** | **PASS (322/322 valid, 240/240 bits exact)** |
| `carry24_big_endian` | `FC B4 51` | `0xA9` | `0x2FE1` | **FALSIFIED** |
| `carry24_little_endian` | `FD B3 50` | `0xA8` | `0x0EBD` | **FALSIFIED** |
| `bytewise_xor` | `0D 4C 51` | `0x52` | `0x2230` | **FALSIFIED** |
| `rx_only_identity` | `17 B1 79` | `0xE9` | `0xB4D4` | **FALSIFIED** |

Random 24-bit coincidence probability: `2^-24 = 5.96 × 10^-8`; combined 32-bit (`RX3_ID` + `pt[6]`) coincidence probability: `2^-32 = 2.33 × 10^-10`.

---

## 2. RX Beacon Byte-6 Additive Checksum (`DERIVED` / `MEASURED`)

On `BIND_ACK_RX` frames (`pt[0..2] = 20 CA DE`, `pt[3..5] = RX_ID`), byte `pt[6]` is the 8-bit modular sum of `pt[1..5]`:

```text
pt[6] = (pt[1] + pt[2] + pt[3] + pt[4] + pt[5]) & 0xFF
      = (0xCA + 0xDE + RX_ID[0] + RX_ID[1] + RX_ID[2]) & 0xFF
      = (0xA8 + RX_ID[0] + RX_ID[1] + RX_ID[2]) & 0xFF
```

| Unit | `RX_ID` | Formula Output | Observed `pt[6]` | Status |
|---|---|---|---|---|
| Aircraft A (`RX1`) | `63 E1 E7` | `(0xA8+0x63+0xE1+0xE7) & 0xFF = 0xD3` | `0xD3` | `MEASURED` (discovery set) |
| Aircraft B (`RX2`) | `78 25 AB` | `(0xA8+0x78+0x25+0xAB) & 0xFF = 0xF0` | `0xF0` | `MEASURED` (discovery set) |
| Aircraft C (`RX3`) | `FD B4 51` | `(0xA8+0xFD+0xB4+0x51) & 0xFF = 0xAA` | `0xAA` | `MEASURED` (**prospective blind PASS**, 1/256 FPR) |

Eight alternative formulas (`sum(pt[0:6])`, `sum(pt[3:6])`, `xor(pt[1:6])`, `xor(pt[0:6])`, `xor(pt[3:6])`, `-sum(pt[1:6])`, `~sum(pt[1:6])`, constant `0xD3`) were already falsified by Units 1–2.

---

## 3. Outer `CRC-16/CCITT` (`DERIVED` / `MEASURED`)

- **Parameters:** `poly = 0x1021`, `init = 0xFFFF`, `refin = False`, `refout = False`, `xorout = 0x0000`.
- **Input (18 bytes):** `M = E6 E7 E7 E7 E7 || pt[0..12]`.
- **Placement:** `pt[13] = (CRC >> 8) & 0xFF`, `pt[14] = CRC & 0xFF`.
- **Coverage:** 100% of verified TX and RX frames across Units 1–3.

---

## 4. Inner `CRC-16/MODBUS` (`DERIVED` / `MEASURED`)

- **Parameters:** `poly = 0x8005` (bit-reflected `0xA001`), `init = 0xFFFF`, `refin = True`, `refout = True`, `xorout = 0x0000`.
- **Input (7 bytes):** `M_inner = pt[5..11]` (hop channels + paired RX_ID on `BIND_TX`; throttle, axes, aux/flags on `OPERATIONAL_TX`).
- **Split Placement:** `pt[1] = (CRC_MODBUS >> 8) & 0xFF` (MSB / HI), `pt[12] = CRC_MODBUS & 0xFF` (LSB / LO).
- **Exclusions:** Absent on `BIND_ACK_RX` frames (`0 / 8,097` RX frames pass inner MODBUS).

---

## 5. Channel-Table Offset Invariance vs. Unresolved Base Channel

- **Confirmed Offset Vector (`MEASURED`):** All three transmitters advertise exact relative offsets `Δ = [+0, +3, +25, +29]`:
  - `TX1` (`22 E4 56`): `52 + [0, 3, 25, 29] = [52, 55, 77, 81]`
  - `TX2` (`43 44 6B`): `51 + [0, 3, 25, 29] = [51, 54, 76, 80]`
  - `TX3` (`1A FD 28`): `52 + [0, 3, 25, 29] = [52, 55, 77, 81]`
- **Base-Channel Derivation (`UNRESOLVED`):** Why `TX1` and `TX3` select base channel `52` while `TX2` selects `51` is not yet uniquely determined (domain posterior: `H_FREQ_TX_DERIVED_TABLE = 0.9211`, `H_FREQ_PAIRING_OR_RX_TABLE = 0.0789`; `H_FREQ_UNIVERSAL_TABLE = 0.0000` falsified).

---

## 6. Link-Layer Coding Equations (`DERIVED`)

### 6.1 Rate-1/2 `K=3 (7, 5)` Convolutional Trellis
For input bit stream `u[0..119]` (MSB-first across `pt[0..14]`) with initial state `s[-1] = (u[-1], u[-2]) = (0, 0)`:
```text
y0[k] = u[k] XOR u[k-1] XOR u[k-2]     (G0 = 0b111 = 7 octal)
y1[k] = u[k] XOR u[k-2]                (G1 = 0b101 = 5 octal)
```
Output bits are emitted as `(y0[0], y1[0], y0[1], y1[1], ..., y0[119], y1[119])` (240 bits; 0 flush bits).

### 6.2 `4×4` Bit-Matrix Interleaver
For each 16-bit block `b ∈ {0..14}` with input bits `x[0..15]`:
```text
z[4*c + r] = x[4*r + c],   r ∈ {0..3}, c ∈ {0..3}
```
The permutation is self-inverse (involutive).

### 6.3 Bit-Reversed TI CC2500 PN9 LFSR
State `L ∈ [0, 511]`, initialized to `L = 0x1FF`. For each output byte `n ∈ {0..29}`:
1. Raw CC2500 byte: `w_raw[n] = L & 0xFF`.
2. Bit-reversed wire whitening byte: `w[n] = bit_reverse_8(w_raw[n])`.
3. Clock LFSR 8 times: `fb = ((L >> 0) ^ (L >> 5)) & 1`; `L = ((L >> 1) | (fb << 8)) & 0x1FF`.
4. Coded air byte: `c[n] = interleaved[n] XOR w[n]`.
