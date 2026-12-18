# HOP_CHANNEL_VALIDATION(1) — Independent RF Schedule & Multi-Channel Audit

**Capture audited:** `HOP_CHANNEL_VALIDATION(1).log` (3,074 lines, 1 continuous session, 358.94 s, 3,005 `@raw` packets, 0 duplicate sessions)  
**Decoder pipeline:** `decode_cc2500_fec_interleaved` (`K=3` Viterbi FEC + `4x4` deinterleave + bit-reversed PN9 dewhitening) + outer `CRC-16/CCITT (0x1021)` + inner `CRC-16/MODBUS (0xA001)`  
**Epistemic labels:** `MEASURED` (directly observed in log), `DERIVED` (mathematically proven from measured fields), `INFERRED` (physical explanation consistent with all measurements), `UNRESOLVED` (requires additional bench experiment)

---

## Executive Summary

1. **Primary-channel continuous operation (`MEASURED`):** During this operational session (`OP_ID = 85 C5 3D`, identical to `AUTO_SCAN_01`), the transmitter operated **continuously on `CH52` (2452 MHz)** at **`-25 dBm`** with a **`5,002.6 us` (~200 Hz)** slot period (**89.1%** slot capture occupancy, **1,614 / 1,614 = 100.0%** zero-Viterbi-error frames, and **0** periodic 100 ms gaps). Each slot contains a **back-to-back duplicate transmission** spaced **`41 B = 1,312 us`** start-to-start (observed in **1,605 / 1,614 = 99.44%** of `CH52` frames).
2. **`CH55`, `CH63`, `CH77`, and `CH81` are NOT active secondary hops — they are RF leakage of `CH52` un-squelched by a `102.400 ms` (`100.00 TU`) 802.11 Wi-Fi beacon artifact (`MEASURED` + `DERIVED`):**
   - At `-35 dBm` squelch (`rxraw 40 35`, Windows 0–3), **`CH55`, `CH63`, `CH77`, and `CH81` all recorded `0` packets** over 20.8–39.0 s each. A full-power (`-25 dBm`) secondary hop on any of those channels would have triggered `rxraw 40 35`.
   - At `-75 dBm` squelch (`rxraw 40 75`, Windows 5–8), every dual-CRC-valid packet on `CH55` (551), `CH63` (201), and `CH77` (205) decoded to the **exact same 15-byte plaintext as `CH52`** (`20F685C53D0180808000206025DF8F`), carried the **same back-to-back duplicate tail** (90.5%–91.7%), had the **same `5,006 us` intra-burst slot spacing**, was **25–40 dB weaker** (`-50 dBm` on `CH55`/`CH63`, `-65 dBm` on `CH77`), and suffered **19.4%–21.0% Viterbi-corrected bit errors** (vs. **0.0%** on `CH52`).
   - Crucially, **`CH63` (2463 MHz) is NOT in the advertised table `[52, 55, 77, 81]`**, yet produced **201** valid packets at `-50 dBm` — identical in RSSI, bit-error rate, and burst period to `CH55`.
   - Even **`CH81` (2481 MHz)** received **2 heavily corrupted `CH52` leakage frames** right at the `-75 dBm` squelch edge (`L2789` at `-71 dBm`, **81.2%** bit match to `CH52`'s 240-bit coded packet; `L2792` at `-69 dBm`, **80.0%** bit match, both preserving the `AA E6 E7 E7` back-to-back tail).
   - **Exact burst-period smoking gun (`DERIVED`):** The recurring 95–100 ms burst period on `CH55`, `CH63`, and `CH77` regresses to **`102.3955 ms` (`99.9956 TU`) on `CH55`**, **`102.3990 ms` (`99.9991 TU`) on `CH63`**, and **`102.3902 ms` (`99.9904 TU`) on `CH77`** (where `1 TU = 1,024 us`, the exact IEEE 802.11 Wi-Fi Beacon Interval to `< 10 ppm`). Because `102.400 ms / 5.006 ms = 20.455` is **non-integer**, the burst phase drifts continuously against the transmitter's `5.006 ms` clock — proving the `102.4 ms` periodicity is **external and asynchronous to the RC transmitter**.
3. **Reconciliation with `[52, 55, 77, 81]` (`INFERRED` / `UNRESOLVED`):** The advertised `ch 50` bind table `[52, 55, 77, 81]` is consistent with a **candidate/fallback channel list** (e.g., adaptive single-channel selection or interference fallback, currently parked on `CH52`), **not** continuous 4-channel round-robin hopping during quiet RF conditions.

---

## 1. Per-Channel Independent Decode Summary (`MEASURED`)

### 1.1 High-Squelch Windows (`sync e7e7e7e7`, `rxraw 40 35` = `-35 dBm`)

| Window | Channel | Freq (MHz) | Duration | `@raw` Packets | Dual-CRC Valid |
|---|---|---:|---:|---:|---:|
| Win 0 | CH55 | 2455 | 39.0 s | 0 | 0 |
| Win 1 | CH77 | 2477 | 34.6 s | 0 | 0 |
| Win 2 | CH81 | 2481 | 21.7 s | 0 | 0 |
| Win 3 | CH63 | 2463 | 20.8 s | 0 | 0 |

### 1.2 Sensitive-Squelch Windows (`sync cfcfcfcf`, `rxraw 40 75` = `-75 dBm`)

| Window | Channel | Freq (MHz) | Duration | `@raw` Total | Dual-CRC Valid | Exact 0-Err (`viterbi_err==0`) | FEC-Recovered (`err>=1`) | Median RSSI (vs CH52) | Back-to-Back Tail | Intra-Burst `T_slot` | Burst Period (Wi-Fi TU) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Win 4 | **CH52** | 2452 | 9.05 s | 1,723 | **1,614** (93.7%) | **1,614** (100.0%) | 0 (0.0%) | **-25 dBm (0 dB)** | 1,605 (99.4%) | **5,002.6 us** | Continuous (no 100 ms gaps) |
| Win 5 | **CH55** | 2455 | 33.09 s | 738 | **551** (74.7%) | **436** (79.1%) | 115 (20.9%) | **-50 dBm (-25 dB)** | 505 (91.7%) | 5,006.2 us | **102.3955 ms (99.9956 TU)** |
| Win 6 | **CH77** | 2477 | 9.12 s | 257 | **205** (79.8%) | **162** (79.0%) | 43 (21.0%) | **-65 dBm (-40 dB)** | 188 (91.7%) | 5,006.1 us | **102.3902 ms (99.9904 TU)** |
| Win 7 | **CH81** | 2481 | 24.38 s | 10 | **0** (0.0%) | 0 | 0 | none (2 corrupted at `-69/-71 dBm`) | 2 corrupted | — | Below `-75 dBm` squelch |
| Win 8 | **CH63** | 2463 | 13.20 s | 272 | **201** (73.9%) | **162** (80.6%) | 39 (19.4%) | **-50 dBm (-25 dB)** | 182 (90.5%) | 5,006.6 us | **102.3990 ms (99.9991 TU)** |

*Note on preliminary exact-match counts:* The preliminary exact 30-byte match counts (**438** on CH55, **162** on CH63, **163** on CH77, **0** on CH81) correspond directly to the **zero-bit-error (`viterbi_err == 0`)** subset above (**436 / 162 / 162 / 0**), whereas Viterbi FEC decoding recovers an additional **115 / 39 / 43** bit-corrupted leakage packets that still pass both outer `CRC-16/CCITT` and inner `CRC-16/MODBUS`.

---

## 2. Plaintext Identity & Cross-Channel Comparison (`MEASURED`)

Across all **2,571** dual-CRC-valid frames spanning `CH52`, `CH55`, `CH63`, and `CH77`, **100.00%** decoded to the single identical 15-byte plaintext:

```text
Plaintext (15 B):  20 F6 85 C5 3D 01 80 80 80 00 20 60 25 DF 8F
  pt[0]      = 0x20  (operational header)
  pt[1]      = 0xF6  (packet type / flags)
  pt[2..4]   = 85 C5 3D  (operational ID = (TX_ID + RX_ID) mod 256, identical to AUTO_SCAN_01)
  pt[5]      = 0x01  (throttle neutral = 1)
  pt[6..7]   = 80 80 (unused centered axes)
  pt[8]      = 0x80  (steering neutral = 128)
  pt[9..11]  = 00 20 60 (default switch/trim state)
  pt[12]     = 0x25  (inner status/counter byte)
  pt[13..14] = DF 8F (inner CRC-16/MODBUS over pt[0..12])
```

No channel index, hop counter, or sequence byte differs between `CH52`, `CH55`, `CH63`, and `CH77`.

---

## 3. Hardware-Timestamp Schedule Reconstruction (`MEASURED` + `DERIVED`)

### 3.1 Active Primary Channel (`CH52`)
- **Independently scheduled slot period (`MEASURED`):** `1x` inter-packet interval (`n = 1,426`) = **`5,002.64 us`** (`std = 104.78 us`, `min = 4,712 us`, `max = 5,309 us`); `2x` interval (`n = 176`) = **`10,001.99 us`** (`5,001.00 us / slot`). Nominal frame rate is **`~199.9 Hz`** (`~5.00 ms`).
- **Back-to-back duplicate transmission (`MEASURED`):** In **1,605 / 1,614 (99.44%)** of valid 40-byte `CH52` captures (aligned after `CF CF CF CF`), the second transmission's preamble+sync `AA E6 E7 E7` begins at **exact byte offset 35**:
  - Bytes `0..29` = 30 B coded payload (`240 bits = 960 us` at 250 kbps)
  - Bytes `30..34` = 5 B PA-off/ramp gap (`40 bits = 160 us`)
  - Byte `35` = `AA` (1 B preamble, `32 us`)
  - Bytes `36..40` = `E6 E7 E7 E7 E7` (5 B sync, `160 us`)
  - **Exact duplicate start-to-start spacing:** `41 B = 328 bits = 1,312 us` (`MEASURED`, zero variance across 1,605 frames).
- **Duty cycle on `CH52`:** `2 x 36 B = 72 B` on-air (`2,304 us`) + `160 us` intra-pair gap = `2,464 us` active per `5,003 us` slot (**~49.3% on-air duty cycle**).

### 3.2 Distinguishing Duplicate Transmissions vs. Scheduled Slots vs. External `102.4 ms` Gating
1. **Back-to-back duplicate (`1,312 us`):** Part of the same `5.00 ms` TX slot; carries the exact same payload and sync word, separated by a 5-byte PA-off gap.
2. **Independently scheduled primary slots (`5,003 us`):** Continuous on `CH52` with **89.1%** capture rate (the remaining 10.9% are random `-101 dBm` noise collisions, with no periodic dropout).
3. **External `102.400 ms` (`100.00 TU`) burst gating on `CH55`/`CH63`/`CH77` (`DERIVED`):**
   - Burst widths reach up to **8 consecutive `5.006 ms` packets (~40 ms)** on `CH77`, which is physically impossible for a brief 1-slot secondary hop and instead matches a wideband RF energy / AGC / front-end desense window lifting the CC2652P sniffer's `-75 dBm` squelch every `100 TU = 102,400 us` (e.g., an ambient 2.4 GHz 802.11 AP on Wi-Fi ch 11 = 2462 MHz overlapping `CH55`–`CH77`).
   - Because `102.400 ms / 5.003 ms = 20.468` is non-integer, the burst start times beat against the TX's `5.003 ms` clock (alternating between `~100 ms` and `~105 ms`, explaining the preliminary 95–100 ms observation).

---

## 4. Minimum Additional Experiment Necessary (`UNRESOLVED` Closure)

To close the remaining schedule question — whether `[52, 55, 77, 81]` is a **static single-channel-selected table** (one active channel chosen per bind/boot), an **AFH fallback table** (switches to `55`, `77`, or `81` only when `CH52` is jammed/noisy), or a **receiver-commanded channel switch** — only **one minimal bench experiment** is needed:

1. **Leakage & Control-Channel Verification (2 minutes, RX off or on):**
   - Place the TX at **1–2 m distance** (or add ~20 dB attenuation so `CH52` is `-45..-55 dBm` instead of `-25 dBm`, avoiding CC2652P front-end overload), keep `rxraw 40 35` (or `rxraw 40 60` with TX attenuated), and capture **5 s** on **`CH52`**, **`CH55`**, **`CH77`**, **`CH81`**, plus an **off-table control channel `CH40` (2440 MHz)** far from Wi-Fi ch 11.
   - *Expected result if parked on `CH52` with leakage:* `CH55`/`CH63`/`CH77`/`CH40` all drop to `0` packets once `CH52` front-end overload is removed.
2. **Fresh-Bind Primary-Channel Selection Check (2 minutes, TX + RX power-cycle):**
   - Power-cycle TX + RX **twice** while sniffing **`CH50`** (bind) for 3 s, then **`CH52`**, **`CH55`**, **`CH77`**, and **`CH81`** for 3 s each at `rxraw 40 35` (`-35 dBm`).
   - *What this resolves definitively:* Whether the transmitter **always parks on `hops[0] = CH52`**, selects a different channel from `[52, 55, 77, 81]` per bind, or switches channels when `CH52` has interference.

---

## 5. Guidance for Experimental Transmitter Implementation (Configurable Schedule)

- **Keep RF schedule host-configurable** (do not hardcode hopping).
- **Measured default operational parameters for initial bench test (Sonoff OTA verification):**
  - Primary channel: `CH52` (`2452 MHz`) — configurable from `[52, 55, 77, 81]`
  - Slot period: `5,003 us` (`~200 Hz`) — configurable
  - Duplicate transmission: enabled (`2x` per slot), start-to-start spacing `1,312 us` (`160 us` PA-off gap between 36 B frames at 250 kbps) — configurable
  - Multi-channel traversal: optional/disabled by default until the fresh-bind experiment confirms whether `CH55`/`CH77`/`CH81` are ever selected as active channels.
