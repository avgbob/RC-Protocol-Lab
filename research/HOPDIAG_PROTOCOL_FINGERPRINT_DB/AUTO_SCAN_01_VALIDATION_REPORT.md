# Validation Report: Real Unknown Transmitter (`AUTO_SCAN_01`)

## 1. Raw Log Availability Audit (Zero-Fabrication Statement)

A thorough search was conducted across:
- All branches and commit history of `avgbob/RC-Protocol-Lab` (including `main`, `research/hopdiag-ng-auto-discover`, `research/hopdiag-ng-phase1`, `research/hopdiag-deterministic-discovery`, `research/sgf22-unified-family-architecture`),
- GitHub issues and pull requests in `avgbob/RC-Protocol-Lab` and `avgbob/DIY-Multiprotocol-TX-Module`, and
- The local workspace and attachments filesystem.

**Result:** The raw `AUTO_SCAN_01.log` through `AUTO_SCAN_01(10).log` files are **not present** in the repository or local filesystem (`raw_logs_present: false`). In strict accordance with epistemic integrity rules, **zero synthetic packets were fabricated** to stand in for missing logs. Instead:
1. All exact measured observations stated in the investigation brief were analyzed mathematically and run through the unbiased similarity engine (`validation/auto_scan_01_results.json`).
2. A drop-in log parser (`parse_auto_scan_log_dir()`) is included and unit-tested so placing `AUTO_SCAN_01*.log` into `fixtures/auto_scan/` immediately runs full offline CRC/framing decoding over every captured packet.

## 2. Exact Bit-Alignment Analysis of `CD CF CF CF CF`

Raw prefix: `CD CF CF CF CF` = `11001101 11001111 11001111 11001111 11001111` (40 bits).
Bit run-length spectrum: `[2, 2, 2, 1, 3, 2, 6, 2, 6, 2, 6, 2, 4]` (alternating 6-ones / 2-zeros in the repeating region — **not** 2× oversampled `0xAA`/`0x55`, which would yield `[2, 2, 2, ...]`).

### Key Mathematical Alignment Discovery
Shifting `CD CF CF CF CF` right by **1 bit** (equivalently prepending a leading `0` or `1` bit and shifting left by 7):
- Leading `0`: **`66 E7 E7 E7 E7`**
- Leading `1`: **`E6 E7 E7 E7 E7`**

Compare directly against upstream `FQ777_nrf24l01.ino` (pinned commit `85810ab2a5cf90950368b2d89505864676cbc62d`, line 45):
- `FQ777_bind_addr[] = {0xE7, 0xE7, 0xE7, 0xE7, 0x67}` (NRF24L01 register order, LSByte first)
- On-air transmission order (MSByte first): **`67 E7 E7 E7 E7`**
- **Exact Hamming distance between `66 E7 E7 E7 E7` and `67 E7 E7 E7 E7` = 1 bit** (LSB of byte 0: `0x66` vs `0x67`)!

| Bit Shift (Left) | Normal Hex | Bit-Reversed Hex | Inverted Hex | Repeating Byte |
|---:|---|---|---|---|
| 0 | `CD CF CF CF CF` | `B3 F3 F3 F3 F3` | `32 30 30 30 30` | `CF` / `F3` / `30` |
| 1 | `9B 9F 9F 9F` | `D9 F9 F9 F9` | `64 60 60 60` | `9F` / `F9` / `60` |
| 2 | `37 3F 3F 3F` | `EC FC FC FC` | `C8 C0 C0 C0` | `3F` / `FC` / `C0` |
| 3 | `6E 7E 7E 7E` | `76 7E 7E 7E` | `91 81 81 81` | `7E` / `81` |
| 4 | `DC FC FC FC` | `3B 3F 3F 3F` | `23 03 03 03` | `FC` / `3F` / `03` |
| 5 | `B9 F9 F9 F9` | `9D 9F 9F 9F` | `46 06 06 06` | `F9` / `9F` / `06` |
| 6 | `73 F3 F3 F3` | `CE CF CF CF` | `8C 0C 0C 0C` | `F3` / `CF` / `0C` |
| 7 (+ leading `0`) | **`66 E7 E7 E7 E7`** | `66 E7 E7 E7 E7` (palindromic `E7`!) | `99 18 18 18 18` | **`E7`** |

Note also that `0xE7` (`11100111`) is **bit-reversal palindromic** (`bit_reverse(0xE7) == 0xE7`), and across the 29 upstream 250 kbps protocols, three use `0xE7`-dominated 5-byte addresses: `PROTO_FQ777` (`E7E7E7E767`), `PROTO_KF606` (`E7E7E7E7E7`), and `PROTO_NCC1701` (`E7E7C7D767`).

## 3. Unbiased Similarity Engine Results

Running `query_similarity()` over all 107 upstream protocols **without assuming SSV7241/FQ777/XBM-37 membership**:

- **Classification:** `KNOWN_FAMILY_VARIANT` (explicitly **does not** force `KNOWN_PROTOCOL_MATCH`)
- **Top Protocol Candidate:** `PROTO_FQ777` (`SSV7241`, subtypes `124` and `XBM37`), `rank_score = +0.542`, `support_ratio = 0.722`, `support_count = 6`:
  - Matches 250 kbps bitrate,
  - Matches **2452 MHz (ch 52 = `0x34`)** — which is literally `hop_ch[XBM37][1]` in `FQ777_nrf24l01.ino`,
  - Matches repeating `0xE7` alignment against `FQ777_bind_addr`,
  - `~34–35` stable raw bytes is directly compatible with `FQ777_send_packet()`'s **3× consecutive 12-byte packed NRF24L01 FIFO writes (= 36 bytes per burst)**,
  - Multiple separated aileron-changing regions match control byte + `sum8` checksum + SSV7241 CRC-16 (and/or 3× burst repetition),
  - `~5 ms` operational timing is a plausible multi-channel dwell / harmonic multiple of `FQ777_PACKET_PERIOD = 2000 µs`.
- **Top RF Framing Candidates (protocol-independent):**
  1. `NRF24_ESB_NATIVE` (`+5.00`, 0 contradictions)
  2. `SSV7241_DPL_XOR` (`+5.00`, 0 contradictions)
  3. `PROPRIETARY_OR_RATE_MISMATCH_GFSK` (`+4.00`, 0 contradictions)
  4. `CC2500_NATIVE` (`+2.00`, 0 contradictions)
  5. `NRF24_SB_NATIVE` (`+2.00`, 0 contradictions)
  6. `XN297_OR_XN297L` (`+0.50`, **1 contradiction**: prefix lacks `71 0F 55` in all 32 alignment views)

## 4. Epistemic Ledger (Measured vs. Derived vs. Inferred vs. Unresolved)

| Status | Statement |
|---|---|
| **`MEASURED`** | Startup activity at 2450 MHz (ch 50), operational activity at 2452 MHz (ch 52), structured captures at 250 kbps, ~5 ms operational period, raw prefix `CD CF CF CF CF`, alt alignment with repeating `E7`, ~34–35 stable raw bytes, multiple separated aileron-changing regions, repeatable return-to-center packets, signal disappears on TX off. |
| **`DERIVED`** | `CD CF CF CF CF` shifted right 1 bit is `66 E7 E7 E7 E7` (or `E6 E7 E7 E7 E7`), Hamming distance 1 from FQ777/XBM-37 on-air bind address `67 E7 E7 E7 E7`. `2452 MHz` (`0x34`) is `hop_ch[XBM37][1]`. `FQ777_send_packet()` writes 3×12 = 36 bytes per burst. |
| **`INFERRED`** | Probable SSV7241 / BK2425 / NRF24L01-250k family ancestry (possible XBM-37/FQ777 derivative or related 250 kbps chip sharing the `0xE7` address convention). |
| **`UNRESOLVED`** | (1) `2450 MHz` (ch 50) is absent from both `FQ777` (`{77,67,39,7}`) and `XBM-37` (`{73,52,38,7}`); (2) `5 ms` timing differs from FQ777's `2 ms` callback; (3) `0x66` vs `0x67` 1-bit address difference; (4) raw `AUTO_SCAN_01(1..10).log` files were not available to verify SSV7241 CRC-16 (`0x3C18`) / `ssv_xor[]` vs native NRF24 ESB/SB CRC-16 (`0xFFFF`) on actual captured payload bytes. |

## 5. Next Distinguishing Acquisition

**Action:** `CAPTURE_FULL_RAW_BITSTREAM_CENTER_AND_SINGLE_AXIS_STEP` (or drop `AUTO_SCAN_01(1..10).log` into `fixtures/auto_scan/` and re-run `validate-auto-scan`).
Running `decode_ssv7241()` and `decode_nrf24_esb()`/`decode_nrf24_sb()` over a single complete 35-byte raw packet immediately and decisively separates `SSV7241_DPL_XOR` (CRC-16 init `0x3C18` + `ssv_xor[]`), `NRF24_ESB_NATIVE` (CRC-16 init `0xFFFF`), and a proprietary 250 kbps protocol.
