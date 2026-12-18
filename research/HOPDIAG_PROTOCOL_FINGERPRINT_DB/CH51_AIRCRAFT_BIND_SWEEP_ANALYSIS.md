# CH51 Aircraft-Only Bind Sweep & Channel-Confidence Validation Corpus

**Capture ID:** `rxrawbeacon_aircraft_only_ch48_ch53_sweep_2026-12-18`  
**Capture Window:** `2026-12-18 13:58:40.123 EST` – `14:00:31.683 EST` (`UTC-5`)  
**Configuration:** Aircraft RX powered ON in autonomous bind mode; stock TX powered OFF; CC2652P sniffer at `preset nrf250k`, `sync cfcfcfcf`, `rxraw 40 75` (`-75 dBm` squelch).  
**Decoder Pipeline:** Verified TI CC2500/CC1101 rate-1/2 K=3 (7,5) Viterbi FEC + 4x4 bit de-interleaver + PN9 whitening + outer `CRC-16/CCITT` (over `E6E7E7E7E7 + pt[0..12]`) + inner `CRC-16/MODBUS` check (`pt[5..11]` vs `(pt[1]<<8)|pt[12]`).  
**Preserved Implementation Vectors:** `validation/implementation_test_vectors.json` remains **100% byte-identical** (8 vectors intact, SHA-256 `f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d`).

---

## 1. Archive & Log Deduplication (`MEASURED`)

Outer archive `rxrawbeacon.zip` (`122,248` bytes, SHA-256 `9c528385e3923ec0fa866ecea4d49f1dd9236ca523648b9748d92dc62383f805`) contains **9** entries: 8 top-level `.log` files and 1 redundant nested archive `05_CH52.zip` (`61,450` bytes, SHA-256 `ae0d789786e7f6659633560b10d3db15238304457794e3dc5546950b53143cf6`). Every one of the **8** entries inside `05_CH52.zip` is a **100.0% byte-for-byte SHA-256 duplicate** of the corresponding top-level `.log` file.

| Top-Level File | Uncompressed Bytes | Lines | `@raw` | SHA-256 (prefix) | Exact Duplicate in `05_CH52.zip`? |
|---|---:|---:|---:|---|---|
| `01_CH48.log` | 29,724 | 202 | 190 | `d4b9f1ad687eba1e` | Yes (100% identical) |
| `02_CH49.log` | 877 | 12 | 0 | `92d9cb3aaed76432` | Yes (100% identical) |
| `03_CH50.log` | 26,583 | 182 | 170 | `f17060be768b20a0` | Yes (100% identical) |
| `04_CH51.log` | 223,861 | 1,479 | 1,467 | `ca856dfab9dc9e77` | Yes (100% identical) |
| `05_CH52.log` | 29,005 | 198 | 186 | `75f22c4940d2093d` | Yes (100% identical) |
| `06_CH53.log` | 877 | 12 | 0 | `17cc5dd3c97067b0` | Yes (100% identical) |
| `07_CH50.log` | 26,259 | 179 | 167 | `3b2047a863ee72c0` | Yes (100% identical) |
| `FINAL_STOP.log` | 332 | 4 | 0 | `73b92fa53887278a` | Yes (100% identical) |

After removing the redundant nested archive, the deduplicated dataset contains **7 active `rxraw 40 75` segments** (`01_CH48` through `07_CH50`, `2,180` total `@raw` packets) plus 1 stop-only log (`FINAL_STOP.log`).

---

## 2. Independent FEC, CRC, RSSI, BER & Timing Verification (`MEASURED`)

All **2,080 / 2,180 (95.41%)** outer-CRC-valid frames across all channels decode to the **single** aircraft bind beacon plaintext:
- **Plaintext (15 B):** `20CADE63E1E7D30000000000003EA0` (`RX_ID = 63E1E7`, outer `CRC-16/CCITT = 0x3EA0` valid, inner `CRC-16/MODBUS = False` on **2,080 / 2,080** frames, **0** dual-CRC frames, **0** TX frames).
- **Duplicate-tail check:** **0 / 2,180 (0.00%)** frames contain a duplicate preamble/sync tail (`HD <= 5` bits), confirming `BIND_ACK_RX` is transmitted as a single 36-byte frame.

| Seg | File | CH (MHz) | `Δf` vs CH51 | EST Window (Dur) | `@raw` | Next `@ok stop rx` | Outer-CRC Valid | 0-Err / Vit-Rec (Mean / Max Err) | Valid RSSI (min / p10 / med / p90 / max dBm) | `ΔRSSI` vs CH51 | Short `Δt` Med (`5–7.5 ms`) | `R102.4` (MCU) | OLS Burst Period | Class |
|---:|---|---|---:|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---|
| 1 | `01_CH48.log` | **48** (2448) | `-3 MHz` | 13:58:40 (15.27 s) | 190 | 200 | 164 (86.3%) | 128 / 36 (1.50 / 4) | `-65 / -58 / -57 / -56 / -53` | `-26 dB` | `6,387 µs` | **0.9359** | `102.391 ms` | Gated bleed-through |
| 2 | `02_CH49.log` | **49** (2449) | `-2 MHz` | 13:58:56 (15.24 s) | 0 | 0 | 0 | — | — | `< -44 dB` | — | — | — | Zero-packet notch |
| 3 | `03_CH50.log` | **50** (2450) | `-1 MHz` | 13:59:12 (15.24 s) | 170 | 178 | 152 (89.4%) | 119 / 33 (2.39 / 9) | `-63 / -63 / -62 / -61 / -60` | `-31 dB` | `6,390 µs` | **0.9557** | `102.398 ms` | Gated bleed-through |
| **4** | `04_CH51.log` | **51** (2451) | **`0 MHz`** | 13:59:28 (15.22 s) | **1,467** | 0* | **1,467 (100.0%)** | **1,467 / 0 (0.00 / 0)** | **`-38 / -37 / -31 / -30 / -30`** | **`0 dB`** | **`6,386 µs`** | **0.0221** | Continuous | **True TX (CH51)** |
| 5 | `05_CH52.log` | **52** (2452) | `+1 MHz` | 13:59:44 (15.32 s) | 186 | 189 | 155 (83.3%) | 119 / 36 (1.83 / 4) | `-65 / -64 / -62 / -61 / -59` | `-31 dB` | `6,388 µs` | **0.9505** | `102.392 ms` | Gated bleed-through |
| 6 | `06_CH53.log` | **53** (2453) | `+2 MHz` | 14:00:00 (15.24 s) | 0 | 0 | 0 | — | — | `< -44 dB` | — | — | — | Zero-packet notch |
| 7 | `07_CH50.log` | **50** (2450) | `-1 MHz` | 14:00:16 (15.24 s) | 167 | 0* | 142 (85.0%) | 108 / 34 (1.79 / 3) | `-65 / -63 / -62 / -62 / -59` | `-31 dB` | `6,383 µs` | **0.9320** | `102.394 ms` | Gated bleed-through |

**Segments 4 and 7 were followed by an MCU counter reset/re-init prior to the next `stop` response (`rx=0`). On Segments 1, 3, and 5, `next @ok stop rx` exceeds logged `@raw` by 3–10 packets arriving in the ~0.25 s between host session-end and the next session's `stop` command.*

### Key CH51 Verification & Newly Discovered Aircraft Bind Superframe (`MEASURED` & `DERIVED`)
- **Byte-for-byte identity on CH51:** All **1,467 / 1,467 (100.00%)** CH51 packets match the exact 30-byte `E7`-aligned FEC/whitened vector `99C71625A18873A9B5CB202ABB4AE2D82ABEB41BB6B05DF1E69A9760DFEC` (and `CF`-aligned first 30 bytes `338E2C4B4310E7536B9640557695C5B0557D68376D60BBE3CD352EC1BFD8`) with **0** Viterbi bit errors.
- **Short-interval timing (`n = 1,175`):** `min = 6,311 µs`, `p10 = 6,350.0 µs`, **`median = 6,386.0 µs`**, `mean = 6,443.77 µs`, `p90 = 6,608.0 µs`, `max = 6,675 µs`, `std = 104.83 µs` (bimodal peak at `6,350–6,399 µs` and `6,550–6,649 µs`), plus `154` single-missed-slot `2×` intervals (median `12,945.5 µs`).
- **Aircraft `109.665 ms` 17-slot bind superframe (`MEASURED` + `INFERRED`):** CH51 contains **137** periodic silent gaps (`min = 38,662 µs`, **`median = 38,765 µs`**, `p90 = 45,118 µs`, `max = 45,184 µs`) repeating every **`109.665 ms`** (`mean = 109,664.7 µs`, `median = 109,669.0 µs`, Rayleigh **`R = 0.9926`** at `109.669 ms`, versus **`R = 0.0113`** at `102.400 ms`). Each superframe consists of up to **12 active TX beacon slots** (`~70.9 ms`) followed by a **6-slot silent window** (`~38.765 ms ≈ 6 × 6,451 µs`), totaling `17 × 6.451 ms = 109.665 ms`. This `~38.8 ms` quiet window is consistent with the aircraft switching to **CH50** to listen for ~7 consecutive `~5.36 ms` TX bind frames (`INFERRED`).
- **Off-channel selectivity signature (`MEASURED`):** Relative to CH51 (`-31 dBm`), adjacent `±1 MHz` channels (CH50 twice, CH52 once) sit symmetrically at **`-62 dBm` (`-31 dB`)**, `±2 MHz` channels (CH49, CH53) fall into a symmetric **`> 44 dB` notch** (0 packets), and `-3 MHz` (CH48) re-emerges at **`-57 dBm` (`-26 dB`)** — matching the low-IF image/selectivity lobe previously seen at `+3 MHz` (CH55 vs CH52, `-25 dB`). All 4 off-channel bleed-through segments lock to `102.391–102.398 ms` (`99.991–99.998 TU`, `R102.4 = 0.9320–0.9557`).

---

## 3. Complete Frequency-Role Classification & Split-Frequency Bind Impact

| Channel (Freq) | Verified Role | Origin | Families | CRC | Framing | Nominal Slot | `R102.4` |
|---|---|---|---|---|---|---:|---:|
| **CH50 (2450 MHz)** | **TX Bind (Primary)** | Transmitter | `BIND_UNPAIRED`, `BIND_PAIRED` | Dual (CCITT + MODBUS) | Single 36 B | `~5,359 µs` | `< 0.07` |
| **CH51 (2451 MHz)** | **Aircraft Bind (Primary)** | Aircraft RX | `BIND_ACK_RX` (`20CADE...3EA0`) | Outer CCITT only (`0x3EA0`) | Single 36 B | `~6,386 µs` (`109.7 ms` SF) | **`0.0221`** |
| **CH52 (2452 MHz)** | **Operational Control (Primary)** | Transmitter | `OP_THR0/1/2`, `OP_ACTIVE` | Dual (CCITT + MODBUS) | Dup pair (`1,312 µs`) | `~5,003 µs` | `< 0.04` |
| **CH48, 55, 63*, 77, 81** (and off-role CH50/52) | **Gated Off-Channel Bleed-Through** | Receiver selectivity | Same plaintext as active primary | Inherits active primary | Inherits active primary | Same intra-burst | `0.878–0.997` |
| **CH40*, 49, 53** (and `-35 dBm` sweeps) | **Zero-Packet Control / Notch** | None above squelch | None | — | — | — | — |

**CH40 and CH63 are off-table control channels.*

### Split-Frequency Bind Architecture Impact on HOPDIAG-NG
The protocol uses a **split-frequency bind handshake** separated by **`+1 MHz`**: the transmitter broadcasts `BIND_UNPAIRED`/`BIND_PAIRED` on **CH50 (2450 MHz)** while the aircraft broadcasts `BIND_ACK_RX` on **CH51 (2451 MHz)**. HOPDIAG-NG's bind state machine should therefore:
1. Transmit single-frame `BIND_UNPAIRED` (`EDEDED`) on **CH50** every `~5,359 µs` (host-configurable).
2. Tune its RX listen window to **CH51 (2451 MHz)** (rather than listening on CH50, where `BIND_ACK_RX` is attenuated by `-31 dB`) to receive continuous, zero-error outer-CRC-only `20 CA DE <RX_ID[3]> D3 000000000000 <CCITT>` frames (accounting for the aircraft's `~38.8 ms` listen gap per `109.7 ms` superframe).
3. Switch `pt[9..11]` to `RX_ID` (`BIND_PAIRED`) on **CH50** until `BIND_ACK_RX` ceases on **CH51**, then transition to operational back-to-back duplicate pairs on **CH52** (host-configurable schedule).

---

## 4. Channel-Confidence Validation Corpus (`validation/channel_confidence_corpus.json`)

Combining all three verified multi-channel experiments (**17** cumulative RF-schedule segments + **14** fresh-bind segments [3 dual-family CH50 segments split per family] + **7** CH51 aircraft-only sweep segments = **41 labeled observations**):

| Ground-Truth Class | Count | Channels Represented | Observed `R102.4` Range | Observed Zero-Viterbi-Error Rate | Fixed-Geometry `ΔRSSI` vs Peak |
|---|---:|---|---:|---:|---:|
| `true_tx_continuous` | **9** | CH50, CH51, CH52 | **`0.0200 – 0.0890`** | **`97.76% – 100.00%`** | `0.0 dB` |
| `gated_off_channel_bleedthrough` | **24** | CH48, 50, 52, 55, 63, 77, 81 | **`0.8778 – 0.9968`** | **`0.00% – 80.60%`** | `-26.0 to -46.0 dB` |
| `zero_packet_control` | **8** | CH40, 49, 53, 55, 63, 77, 81 | — | — | `< -44 dB` / below squelch |

- **100.0% classification separation** across all 41 observations with zero overlap on both geometry-invariant discriminators: `R102.4 <= 0.25` (observed max `0.0890`) vs `R102.4 >= 0.75` (observed min `0.8778`), and zero-Viterbi-error rate `>= 95.0%` (observed min `97.76%`) vs `<= 85.0%` (observed max `80.60%`).
