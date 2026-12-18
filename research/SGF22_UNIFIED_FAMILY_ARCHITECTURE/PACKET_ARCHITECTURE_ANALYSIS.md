# Packet-Generation Architecture Analysis

*Supporting script & data:* `scripts/analyze_family_packets_and_timing.py`, `data/family_packets_and_timing.json`, `PROTOCOL_FIELD_COMPARISON.csv`.

## 1. Primary-Capture Packet Formats

Every format below was verified directly from raw captures in `NEWLY_RECOVERED_PRIMARY_CAPTURES/` `[MEASURED]`:

### A. Gen-1 Legacy SGF22 Bind Packet (12 bytes, fixed addr `C7 95 3C BB A5`)
```
Byte:   [0]   [1]   [2]   [3]   [4]   [5]   [6]   [7]   [8]   [9]  [10]  [11]
F22 :   5B    26    1F    61    04    7F    80    7A    00    00    AA    55
J20 :   5E    26    00    0B    03    7E    7E    81    00    00    AA    55
        |     |     |--ID--|    |------TREA 8b------|   |flags|    |-magic-|
       hdr   seq
```
- Header byte `[0]`: `0x5B` (F22), `0x5E` (J20, `+3`), `0x61` (F22S/T28, `+6`), `0xC5` (CX10, `+0x6A`).
- Notice `0x5B - 0x1B = 0x40` (bind bit = bit 6!), `0x5E - 0x1E = 0x40`, `0x61 - 0x21 = 0x40`, `0xC5 - 0x85 = 0x40`! **Bit 6 of `packet[0]` is the universal Gen-1 bind-mode flag** `[DERIVED]`.

### B. Gen-1 Legacy SGF22 Flight Packet (12 bytes, fixed addr `C7 95 3C BB A5`)
```
Byte:   [0]   [1]   [2]   [3]   [4]   [5]   [6]   [7]   [8]   [9]  [10]  [11]
F22 :   1B    BA    1F    61    04    7F    80    7A    04    00    42    10
J20 :   1E    0A    00    0B    03    7E    AD    80    84    00    42    10
T28 :   21    F6    0D    B6    01    81    80    82    04    00    42    10
CX10:   85    D0    4C    D7    00    7F    7F    7F    04    00    42    10
        |     |     |--ID--|    |------TREA 8b------|   |flags|    |trailer|
       hdr   seq
```
- **All 5 Gen-1 variants** share: TREA 8-bit sticks at `[4..7]`, 2-byte ID at `[2..3]`, mode/feature flags at `[8..9]`, and constant trailer `42 10` at `[10..11]` `[MEASURED]`.
- **Header `[0]` encodes model/protocol variant**, NOT a clean bitfield version number: `0x1B, 0x1E, 0x21` step by `+3` (F22 -> J20 -> F22S/T28), while CX10 jumps to `0x85` (`+0x6A`, non-Enhanced) `[MEASURED]`.

### C. Gen-2 SAYZON F35 Bind & Flight Packets (8 bytes bind / 9 bytes flight)
```
Bind A0 (8B, addr C7 95 3C BB A5, CH28):  A0  09  0B  81  00  id0 id1 id2
Bind A1 (8B, addr C7 95 3C BB A5, CH28):  A1  00  00  00  00  id0 id1 id2

Flight  (9B, addr 55 id0 id1 id2 crc8):
Byte:   [0]       [1]  [2]  [3]  [4]   [5]   [6]   [7]   [8]
F35 :   seq|0x80   T    R    E    A    mode  aux    10    42
```

---

## 2. Structural Transformation Test: Is F35's 9-Byte Frame Derived from Legacy 12-Byte SGF22?

Comparing byte-by-byte `[DERIVED]`:

| Structural Component | Gen-1 Legacy SGF22 (12B) | Gen-2 SAYZON F35 (9B) | Byte Delta | Transformation Interpretation |
|---|---|---|---:|---|
| Model/type header | `packet[0]` (`1B/1E/21/85`) | **Removed** (flight address `0x55` + `A0[1..4]` identify session) | `-1 B` | Moved to bind/addressing |
| Sequence counter | `packet[1]` (`02..7A` + opt `0x80`) | `packet[0]` (`((slot>>1)&3C)|(slot&1)|0x80`) | `0 B` | Retained at byte 0; still uses bit 7 (`0x80`) flag + step-4 tour counter |
| Transmitter ID | `packet[2..3]` (2 bytes in payload) | **Moved to RF address** `55 id0 id1 id2 crc8` (3 bytes) | `-2 B` | Hardware RF address filtering replaces software payload-ID check |
| 4× 8-bit sticks | `packet[4..7]`: `T R E A` | `packet[1..4]`: `T R E A` | `0 B` | **Identical order & 8-bit scaling** |
| Mode & feature flags | `packet[8..9]` (2 bytes) | `packet[5..6]` (2 bytes) | `0 B` | **Identical 2-byte width**; bit layout changed |
| Constant trailer / trims | `packet[10..11]`: `42 10` | `packet[7..8]`: `10 42` | `0 B` | **Same 2 bytes, swapped order** |
| **Total payload** | **12 bytes** | **9 bytes** | **`-3 B`** | **Exact accounting: `12 - 1 - 2 = 9`** |

**Adversarial assessment `[INFERRED]`:**
- The byte-level accounting (`-1` header, `-2` payload ID -> moved into RF address, preserving TREA sticks, 2 flag bytes, bit-7 sequence flag, step-4 tour counter, and the `42 10` / `10 42` pair) is **strongly consistent with a Gen-2 firmware evolution of the same OEM codebase**.
- However, without OEM source code or an intermediate capture (e.g., 10B or fixed-addr 9B), we classify the *causal* derivation as `[INFERRED]`, not `[MEASURED]`. In particular, the reason `42 10` reversed to `10 42` (endian swap of a 16-bit trim/neutral word vs. deliberate constant reorder) remains `UNRESOLVED`.
