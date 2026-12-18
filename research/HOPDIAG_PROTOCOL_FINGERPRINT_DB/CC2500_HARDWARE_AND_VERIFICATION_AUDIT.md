# Independent Verification Audit, Preamble/Sync Proof, CC2500 Hardware Equivalence & Implementation Test Vectors

**Primary source log:** \`AUTO_SCAN_01(20261218-164213).log\` (75,752 lines, 1 continuous session; newest available attachment — no separate post-\`164213\` frequency-capture file was attached yet)  
**Machine-readable test vectors:** \`validation/implementation_test_vectors.json\` (8 vectors, 8/8 verified byte-for-byte against real captured \`@raw\` frames)  
**Epistemic labels used throughout:** \`MEASURED\` (directly observed in raw RF log), \`DERIVED\` (mathematically verified from measured data), \`SIMULATED\` (verified in offline software encoder/decoder), \`INFERRED\` (reasoned from indirect evidence), \`UNRESOLVED\` (requires additional RF capture / hardware test).

---

## 1. Frequency Capture Audit Across \`AUTO_SCAN_01(20261218-164213).log\`

| Channel / Frequency | Capture Type in \`164213\` | Raw Packets | Independent Decode Verification | Epistemic Status |
|---|---|---:|---|---|
| **\`ch 50\` (2450 MHz)** | \`sync aa 55\`, \`nrf250k\` (2 windows: L3,288–5,224 & L25,606–26,748) + \`rssiscan\` (\`-26 dBm\`) | 3,379 | **2,613 / 2,615 (99.92%)** high-RSSI \`CDCFCFCFCF\` frames pass exact TI-style PN9 + 4×4 + K=3 FEC + outer \`CRC-16/CCITT\`; 2,608/2,615 pass inner \`CRC-16/MODBUS\` (7 are short bind-ACK frames with outer CRC only) | \`MEASURED\` |
| **\`ch 52\` (2452 MHz)** | \`sync aa 55\`, \`e7e7e7e7\`, \`cfcfcfcf\` (\`nrf250k\`) + \`rssiscan\` (\`-25 dBm\`) | 68,356 | **35,833** high-RSSI frames pass both outer \`CRC-16/CCITT\` and inner \`CRC-16/MODBUS\` (98.40% in \`163452\`, 98.92% in unseen \`164213\`, 112/112 unseen distinct plaintexts) | \`MEASURED\` |
| \`ch 100\` (2500 MHz) | Brief \`preset flysky\` probe (L3,591) | 8 | Noise / out-of-band probe (0 valid frames) | \`MEASURED\` |
| **\`ch 55, 77, 81\` (2455, 2477, 2481 MHz)** | Advertised in \`ch 50\` bind beacon \`pt[5..8] = 34 37 4D 51\`; no dedicated \`rxraw\` capture yet in \`164213\` | 0 \`@raw\` | Early \`rssiscan\` sweeps showed \`max = -51 / -54 / -44 dBm\` (run prior to/outside active operational hop dwell) | \`UNRESOLVED\` (awaiting dedicated \`rxraw\` on \`ch 55, 77, 81\`) |

---

## 2. Hop-Table Derivation, Bind Identity, Packet Timing, Neutral Variants & Unused Axes

### 2.1 Bind Identity & Operational ID Derivation (\`DERIVED\` — 1-in-16.7M Exact Identity)
Three distinct startup packet types were captured on \`ch 50\` (2450 MHz):
1. **Unpaired TX Bind Beacon:** \`20 5E | 22 E4 56 | 34 37 4D 51 | ED ED ED | 4B | 11 69\` (\`TX_ID = 22 E4 56\`, hop channels \`[52, 55, 77, 81]\`, wildcard \`RX_ID = ED ED ED\`).
2. **RX Bind-ACK Packet:** \`20 CA | DE 63 E1 E7 D3 00 00 00 00 00 | 00 | 3E A0\` (echoes \`RX_ID = 63 E1 E7\`; outer \`CRC-16/CCITT\` valid, no inner payload CRC).
3. **Paired TX Bind Beacon:** \`20 72 | 22 E4 56 | 34 37 4D 51 | 63 E1 E7 | AE | 21 F6\` (\`TX_ID = 22 E4 56\`, same hop table, paired \`RX_ID = 63 E1 E7\`).
4. **Operational \`pt[2..4]\` Derivation:** Across all **35,833 / 35,833 (100.00%)** CRC-valid operational frames on \`ch 52\`, \`pt[2..4] = 85 C5 3D\`, which satisfies the exact bytewise modular sum:
   - \`(0x22 + 0x63) mod 256 = 0x85\`
   - \`(0xE4 + 0xE1) mod 256 = 0xC5\`
   - \`(0x56 + 0xE7) mod 256 = 0x3D\`
   - Probability of coincidence: \`2^-24 = 1 / 16,777,216\` (\`DERIVED\`; confirming across a second TX/RX pair or power cycle remains \`UNRESOLVED\`).
- **Hop-Table Derivation (\`[52, 55, 77, 81]\`):** Explicitly transmitted in plaintext in \`pt[5..8]\` of both \`ch 50\` bind beacons (\`MEASURED\`). Whether \`[52, 55, 77, 81]\` is fixed in TX firmware or derived from \`TX_ID = 22 E4 56\` cannot be determined from a single TX unit (\`UNRESOLVED\`).

### 2.2 Packet Timing (\`MEASURED\` via Hardware Microsecond Timestamps)
- **Back-to-Back Double-Transmission Gap (40-byte \`cfcfcfcf\` capture, L19,145–20,438):** A second packet begins at byte offset 36 (30B coded payload + ~4B PA-off noise gap + \`AA E6 E7 E7 E7\`), i.e., **~36 bytes = 1,152 µs** start-to-start (~128 µs PA-off inter-packet gap).
- **Operational \`ch 52\` Cadence (30,473 intervals, L27,406–75,752):** Exact integer multiples of **\`5.005 ms\`**:
  - \`1×\`: median **\`5,005 µs\`** (p10–p90: \`4,857–5,154 µs\`, 19.1%, \`n = 5,826\`)
  - \`2×\`: median **\`10,013 µs\`** (p10–p90: \`9,915–14,840 µs\`, 59.8%, \`n = 18,211\`)
  - \`3×\`: median **\`15,262 µs\`** (19.7%, \`n = 6,006\`)
  - Because the 32-bit sync trigger on \`ch 52\` also fires on ambient RF noise during off-channel slots (median \`-102 dBm\`, ~35% of \`@raw\` lines), the sniffer intermittently re-arms across adjacent \`5.00 ms\` slots. Whether the full 4-channel hop cycle is \`20.0 ms\` (4 × 5.0 ms) or \`10.0 ms\` (4 × 2.5 ms) requires multi-channel captures on \`ch 55, 77, 81\` (\`UNRESOLVED\`).
- **Startup \`ch 50\` Cadence (2,610 intervals):** Clusters at **\`10,665 µs\`** (59.5%), **\`16,014 µs\`** (13.5%), and **\`50,692 µs\`** (26.4%) — consistent with a **\`5.33 ms\`** base slot (\`2× = 10.67 ms\`, \`3× = 16.00 ms\`) plus a ~50.7 ms RX-listen window between bind bursts.

### 2.3 Neutral Variants & Unused Centered Axes (All 35,833 CRC-Valid Operational Packets)
- **\`pt[0]\`:** \`0x20\` on **35,833 / 35,833 (100.00%)** (\`MEASURED\`).
- **\`pt[6..7]\` (unused centered axes):** \`80 80\` on **35,833 / 35,833 (100.00%)** — zero deviations anywhere in the 75,752-line log (\`MEASURED\`).
- **Neutral variants:** At neutral, **Steering (\`pt[8]\`)** is locked at \`128\` (\`0x80\`) across all 21 markers, while **Throttle (\`pt[5]\`)** rests at \`0\`, \`1\`, \`2\`, or \`3\` (2-bit mechanical/potentiometer resting deadband depending on stick release: e.g., \`BASELINE = 0\`, \`AIL CENTER = 1\`, \`T0 CENTER = 3\`). Both even (\`10,749\`) and odd (\`25,084\`) throttle values occur across 142 distinct values (\`0..255\`), and steering spans 142 distinct values (\`11..248\`).
- **\`pt[9..11]\` (trims/flags):** Default \`00 20 60\` on **35,438 / 35,833 (98.90%)**, with two verified non-default values during L22,330–25,135 (both passing inner and outer CRC-16):
  - \`00 20 A0\` (\`n = 297\`): bit 7 set / bit 6 cleared in \`pt[11]\` (rate/mode/switch flag).
  - \`00 1F 60\` (\`n = 98\`): \`pt[10]\` decremented \`0x20 -> 0x1F\` (-1 trim step around \`0x20 = 32\` center).

---

## 3. Preamble & Sync Boundaries: Directly Established vs. Inferred

| Element | Status | Direct Wire Evidence |
|---|---|---|
| **5-byte sync/address \`E6 E7 E7 E7 E7\`** | **\`MEASURED\` (directly established)** | Observed verbatim immediately preceding coded byte 0 in (a) back-to-back 40-byte \`cfcfcfcf\` captures (\`... AA E6 E7 E7 E7\`), (b) 1-bit-shifted \`sync aa 55\` captures (\`CD CF CF CF CF\`, \`n = 5,958\` across \`ch 50\` and \`ch 52\`), and (c) mathematically proven by outer \`CRC-16/CCITT\` covering \`E6 E7 E7 E7 E7 + pt[0:13]\`. |
| **At least 1 byte of \`AA\` preamble immediately before \`E6\`** | **\`MEASURED\` (directly established)** | Directly observed in both 40-byte back-to-back captures (\`8A/CA/95/EA/AA AA E6 E7 E7 E7\`) and \`sync aa 55\` (where \`0x55\` = \`AA << 1 \| MSB(E6)\` triggers immediately before \`CD CF CF CF CF\` with \`0\` intervening bytes on 5,958/5,958 frames). |
| **Exact total preamble length (> 1 byte vs. exactly 1 byte \`AA\`)** | **\`INFERRED\` / \`UNRESOLVED\`** | In 40-byte back-to-back captures, byte 34 (before \`AA E6\`) varies (\`8A, CA, 95, EA, AA\`), indicating PA ramp-up during the ~4-byte inter-packet gap with ~1.0–1.5 bytes of clean \`AA\` (\`10101010\`) before \`E6\`. This matches an nRF24L01/BK2425-style 1-byte \`AA\` preamble (or a short 2-byte \`AA AA\` preamble whose first nibble ramps up). |
| **Coded payload end at byte 29 (bit 239)** | **\`MEASURED\` (directly established)** | Bytes 30–33 after \`E7\` are pure random PA-off noise (every packet unique; decoding bytes 30–31 as a 16th FEC block yields \`err = 3\` garbage \`0x89\`). |

---

## 4. Exact CC2500 Hardware FEC, Interleaving, Whitening & CRC Comparison

**Bottom-line verdict:** **TI CC2500 hardware FEC + hardware whitening + hardware CRC CANNOT natively reproduce this wire format.** Every stage differs from CC2500 silicon (TI SWRS040C §15–16, DN504), proving the transmitter uses **software/MCU or non-CC2500-hardware encoding** — **HOWEVER**, a CC2500, nRF24L01/BK2425, or CC2652P can **emit this exact wire stream bit-for-bit in raw/unencoded FIFO mode** by pre-computing the 30 coded bytes in firmware!

| Pipeline Stage | TI CC2500 Hardware (SWRS040C §15–16) | Discovered Unknown Transmitter | Exact Match? |
|---|---|---|---|
| **Sync Word** | 16-bit (\`SYNC1:SYNC0\`) or 32-bit repeated | **40-bit (5-byte) \`E6 E7 E7 E7 E7\`** | **NO** (matches nRF24/BK2425 5B address) |
| **Whitening vs. FEC Order** | Whitening **BEFORE** FEC/interleaver on TX | Whitening **AFTER** FEC + 4×4 interleaver on TX | **NO** (reversed pipeline order!) |
| **PN9 Bit Order** | MSB-first \`cc2500_pn9_stream\` (\`FF E1 1D 9A...\`) | **Bit-reversed** \`bit_reverse(cc2500_pn9_stream)\` (\`FF 87 B8 59...\`) | **NO** (bit-reversed bytewise) |
| **FEC Generator Polys & Init** | Rate-1/2 \`K=3\`, \`G0=111 (7)\`, \`G1=101 (5)\`, init \`00\` | Rate-1/2 \`K=3\`, \`G0=111 (7)\`, \`G1=101 (5)\`, init \`00\` | **YES** (identical trellis) |
| **Interleaver** | 4×4 bit-matrix transpose (16-bit blocks) | 4×4 bit-matrix transpose (15 × 16-bit blocks = 240 bits) | **YES** (identical transpose) |
| **Padding & Trellis Termination** | Requires fixed length + **2 trellis-terminator zero bytes** (4-byte coded multiple) | **0 terminator bytes** — stops cleanly at 30 coded bytes (15 plaintext bytes) | **NO** (no terminator!) |
| **Outer CRC-16** | \`poly = 0x8005\`, \`init = 0xFFFF\`, payload only (excludes sync) | **\`poly = 0x1021\` (CCITT), \`init = 0xFFFF\`, INCLUDES 5B sync \`E6 E7 E7 E7 E7\`** | **NO** (matches nRF24/BK2425 CRC-16!) |
| **Inner CRC-16** | None in hardware | **\`CRC-16/MODBUS\` (\`0xA001\` ref, \`init = 0xFFFF\`)** over \`pt[5:12]\` -> \`pt[1]=HI, pt[12]=LO\` | **NO** (application layer) |

### Practical MultiProtocol TX Implementation Paths (\`SIMULATED\` / Ready for Bench Test)
1. **nRF24L01 / BK2425 (Cleanest Native Fit):** Set 250 kbps, \`EN_AA = 0\`, \`CONFIG.EN_CRC = 0\`, 5-byte \`TX_ADDR = E7 E7 E7 E7 E6\` (transmitted MSB-first as \`AA E6 E7 E7 E7 E7\`), and write the **30 software-encoded bytes** to the 32-byte FIFO. Emits the exact 36-byte on-air frame with zero overhead.
2. **CC2500 (Raw Pre-Encoded Mode):** Set 250 kbps 2-GFSK, \`MDMCFG1.FEC_EN = 0\`, \`PKTCTRL0.WHITE_DATA = 0\`, \`PKTCTRL0.CRC_EN = 0\`, 16-bit \`SYNC1:SYNC0 = 0xAAE6\`, fixed length = 34 bytes, and write \`E7 E7 E7 E7\` + the **30 software-encoded bytes** to the TX FIFO.
3. **CC2652P Bench TX:** Emit raw 36-byte frame \`AA E6 E7 E7 E7 E7\` + 30 software-encoded bytes at 250 kbps 2-GFSK.

---

## 5. Implementation-Ready Test Vectors (8/8 Verified Byte-for-Byte Against Real \`164213\` Log)

Full intermediate fields (unwhitened interleaved bytes, whitened \`E7\` 30B, \`CF\`-aligned prefix, full 36B on-air stream, and both CRCs) are in \`validation/implementation_test_vectors.json\` and tested in \`tests/test_implementation_vectors.py\`:

| Vector Name | Plaintext 15B (\`pt[0..14]\`) | Inner CRC (\`MODBUS\`) | Outer CRC (\`CCITT\`) | First 8B Coded (\`E7\`) | Real Log Match |
|---|---|---:|---:|---|---|
| \`bind_beacon_unpaired_ch50\` | \`205E22E45634374D51EDEDED4B1169\` | \`5E4B\` | \`1169\` | \`99C7EAF048F1BE1B\` | **YES** |
| \`bind_beacon_paired_ch50\` | \`207222E45634374D5163E1E7AE21F6\` | \`72AE\` | \`21F6\` | \`99C7AFA348F1BE1B\` | **YES** |
| \`bind_ack_rx_ch50\` | \`20CADE63E1E7D30000000000003EA0\` | *n/a* | \`3EA0\` | \`99C71625A188F2AE\` | **YES** |
| \`op_neutral_baseline_ch52\` | \`203685C53D0080808000206035FD8C\` | \`3635\` | \`FD8C\` | \`99C7FF5CE303D0C2\` | **YES** |
| \`op_neutral_t0_ch52\` | \`20F685C53D0180808000206025DF8F\` | \`F625\` | \`DF8F\` | \`99C77310E303D0C2\` | **YES** |
| \`op_thr_half_center_ch52\` | \`203185C53D7B808080002060FEFB43\` | \`31FE\` | \`FB43\` | \`99C7FE6EEB8BD0C2\` | **YES** |
| \`op_thr_full_left_ch52\` | \`202D85C53DFD80800F00206033E8ED\` | \`2D33\` | \`E8ED\` | \`99C7FD1BEB8BD0C2\` | **YES** |
| \`op_thr_full_right_ch52\` | \`207D85C53DFD8080F30020600380D3\` | \`7D03\` | \`80D3\` | \`99C79DB1EB8BD0C2\` | **YES** |

---

## 6. Remaining Barriers to Full Proportional Control

1. **Unverified Hop-Channel Activity & Hop Order (\`ch 55, 77, 81\`):** Only \`ch 50\` and \`ch 52\` have \`@raw\` captures so far. Capturing \`ch 55\`, \`ch 77\`, and \`ch 81\` during operational mode is required to confirm whether all 4 channels carry identical frames and to measure exact hop sequence and slot duration (\`5 ms\` vs. \`2.5 ms\`).
2. **Bidirectional Bind-Handshake Timing (\`ch 50\`):** We observed both TX unpaired/paired beacons and an RX bind-ACK (\`20 CA DE 63 E1 E7 D3 ...\`) on \`ch 50\`, and derived \`OP_ID = (TX_ID + RX_ID) mod 256\`. A live TX bind test (or power-cycle capture with RX powered on/off) is needed to confirm whether the RX requires receiving the paired beacon after sending its ACK before hopping to \`[52, 55, 77, 81]\`, and whether a fixed synthetic \`TX_ID\` + hop table is accepted directly.
3. **Exact Semantic Bit Map of \`pt[9..11]\` (\`00 20 60\` / \`00 20 A0\` / \`00 1F 60\`):** We confirmed \`pt[10]\` is a trim byte centered at \`0x20\` and \`pt[11]\` carries a toggle flag (\`0x60\` vs. \`0xA0\`), but full switch/failsafe/arming bit definitions (if any) need a deliberate button/trim toggle capture.
4. **Proportional Steering & Throttle Curve Verification on Hardware (Props Removed):** We have full 0–255 throttle and ~11–248 steering linearity in plaintext; a live bench replay will verify deadband, arming sequence (e.g., throttle-min requirement), and differential motor response.
