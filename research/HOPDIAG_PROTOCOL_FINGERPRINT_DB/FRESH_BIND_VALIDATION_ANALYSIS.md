# FRESH_BIND_VALIDATION Independent Decode, Bind-Handshake & Timing Analysis

**Capture analyzed:** `FRESH_BIND_VALIDATION.log` (single continuous `mpm_bench_capture` session, 13,145 lines, 0 duplicate lines, 14 `rxraw` segments, 13,043 `@raw` packets; 13:22:48–13:34:51 EST, UTC-5)  
**Decoder pipeline:** Verified TI CC2500-style bit-reversed PN9 de-whitening -> 4x4 bit de-interleaving -> rate-1/2 K=3 (7,5) zero-initialized Viterbi FEC -> outer CRC-16/CCITT (`0x1021`, init `0xFFFF`, over `E6E7E7E7E7 + pt[0:13]`) + inner CRC-16/MODBUS (`0xA001` reflected, init `0xFFFF`, over `pt[5:12]` -> `pt[1]` HI, `pt[12]` LO).  
**Machine-readable results:** `validation/fresh_bind_validation_results.json`  
**Preserved baseline vectors:** `validation/implementation_test_vectors.json` (all 8 vectors preserved 100% byte-identical, SHA-256 `f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d`)

---

## Evidence Classification Legend

- **`MEASURED`**: Directly observed in `FRESH_BIND_VALIDATION.log` via the verified FEC + CRC decoder and hardware timestamps.
- **`DERIVED`**: Deterministic mathematical consequence of measured data (e.g., Rayleigh `R`, phase-drift regression, CRC/ID arithmetic, duplicate-tail bit search).
- **`INFERRED`**: Best-supported protocol or physical interpretation consistent with the measurements, not yet directly isolated by an independent instrument.
- **`UNRESOLVED`**: Remaining ambiguity requiring a targeted controlled measurement.

---

## 1. Session Timeline & Deduplication (`MEASURED`)

`FRESH_BIND_VALIDATION.log` contains **1 continuous session** (13,145 lines, 0 duplicate lines, 0 markers) with **14 `rxraw 40 75` segments** (all `sync cfcfcfcf`, `-75 dBm` squelch; note that 1–2 in-flight `@raw` frames arriving between `> stop` and `< @ok stop` are merged into their parent `rxraw` segment, matching every `@ok stop rx=` hardware counter exactly):

| Seg | CH (MHz) | Window (EST, UTC-5) | Dur (s) | `@raw` | Outer OK | Dual OK | 0-Err / Vit-Rec | Valid RSSI med (p10/p90) | Decoded Family Mix |
|---:|---|---:|---:|---:|---:|---:|---|---:|---|
| 1 | **50** (2450) | 13:23:00–13:24:19 | 79.5 | 870 | 847 | 773 | 826 / 21 | `-31 (-37/-31)` | 773 `BIND_PAIRED`, 74 `BIND_ACK_RX` |
| 2 | **50** (2450) | 13:24:36–13:25:46 | 70.6 | 2,158 | 2,097 | 1,949 | 2,022 / 75 | `-48 (-64/-43)` | 1,949 `BIND_PAIRED`, 148 `BIND_ACK_RX` |
| 3 | **52** (2452) | 13:26:28–13:26:45 | 16.4 | 2,966 | 2,651 | 2,651 | 2,649 / 2 | `-35 (-43/-34)` | 2,408 `OP_THR2`, 243 `OP_THR0` |
| 4 | **55** (2455) | 13:27:07–13:27:23 | 16.1 | 350 | 265 | 265 | 100 / 165 | `-62 (-63/-60)` | 203 `OP_THR2`, 62 `OP_THR0` |
| 5 | **77** (2477) | 13:27:50–13:28:04 | 14.0 | 269 | 182 | 182 | 142 / 40 | `-73 (-74/-72)` | 149 `OP_THR2`, 33 `OP_THR0` |
| 6 | **81** (2481) | 13:28:17–13:28:43 | 25.9 | 102 | 31 | 31 | 0 / 31 | `-81 (-83/-79)` | 27 `OP_THR2`, 4 `OP_THR0` |
| 7 | **52** (2452) | 13:28:59–13:29:57 | 58.6 | 3,703 | 3,273 | 3,273 | 3,273 / 0 | `-35 (-44/-34)` | 3,088 `OP_THR2`, 185 `OP_THR0` |
| 8 | **52** (2452) | 13:30:14–13:30:49 | 35.8 | 257 | 221 | 0 | 138 / 83 | `-61 (-63/-60)` | 221 `BIND_ACK_RX` only |
| 9 | **55** (2455) | 13:31:07–13:31:39 | 31.6 | 15 | 5 | 0 | 0 / 5 | `-64 (-66/-62)` | 5 `BIND_ACK_RX` only |
| 10 | **77** (2477) | 13:31:49–13:32:04 | 15.7 | 134 | 108 | 0 | 57 / 51 | `-73 (-75/-72)` | 108 `BIND_ACK_RX` only |
| 11 | **81** (2481) | 13:32:17–13:32:43 | 26.5 | 63 | 47 | 0 | 2 / 45 | `-74 (-76/-73)` | 47 `BIND_ACK_RX` only |
| 12 | **63*** (2463) | 13:33:12–13:33:26 | 13.5 | 118 | 98 | 0 | 74 / 24 | `-67 (-68/-66)` | 98 `BIND_ACK_RX` only |
| 13 | **52** (2452) | 13:33:53–13:34:28 | 35.1 | 114 | 94 | 0 | 59 / 35 | `-61 (-62/-60)` | 94 `BIND_ACK_RX` only |
| 14 | **50** (2450) | 13:34:39–13:34:51 | 11.9 | 1,924 | 1,893 | 1,853 | 1,883 / 10 | `-35 (-35/-35)` | 1,853 `BIND_PAIRED`, 40 `BIND_ACK_RX` |
| **Tot** | — | **13:23:00–13:34:51** | — | **13,043** | **11,812** | **10,977** | **11,225 / 587** | — | **4 exact plaintexts; 0 `EDEDED`** |

**CH63 is an off-table control channel not in `[52, 55, 77, 81]`.*

---

## 2. Decode & Classification of Every Recurring Packet Family (`MEASURED`)

All **11,812 / 11,812 (100.00%)** outer-CRC-valid packets decode to **exactly four** distinct 15-byte plaintexts. Zero unpaired `EDEDED` bind beacons (`205E22E45634374D51EDEDED4B1169`) occurred anywhere in the capture (valid or corrupted).

| Family | CF 8-Byte Prefix | 15-Byte Plaintext (`pt[0..14]`) | Outer CCITT | Inner MODBUS | Valid (0-Err / Vit) | Dup Tail (`hd<=3`) | Channels Observed |
|---|---|---|---|---|---:|---:|---|
| **`BIND_PAIRED`** | `338F5F4691E37C36` | `20 72 22 E4 56 34 37 4D 51 63 E1 E7 AE 21 F6` | OK (`21F6`) | OK (`72AE`) | **4,575** (4,544 / 31) | **0.26%** (12) | CH50 only (Segs 1, 2, 14) |
| **`BIND_ACK_RX`** | `338E2C4B4310E753` | `20 CA DE 63 E1 E7 D3 00 00 00 00 00 00 3E A0` | OK (`3EA0`) | N/A (none) | **835** (517 / 318) | **0.96%** (8) | CH50, 52, 55, 63*, 77, 81 |
| **`OP_THR2`** | `338EE621C607A185` | `20 F6 85 C5 3D 02 80 80 80 00 20 60 16 11 CA` | OK (`11CA`) | OK (`F616`) | **5,875** (5,685 / 190) | **99.03%** (5,818) | CH52 (99.7% dup), 55, 77, 81 |
| **`OP_THR0`** | `338FFEB9C607A185` | `20 36 85 C5 3D 00 80 80 80 00 20 60 35 FD 8C` | OK (`FD8C`) | OK (`3635`) | **527** (479 / 48) | **98.67%** (520) | CH52 (100% dup), 55, 77, 81 |

- **Prefix collision note (`MEASURED`):** `OP_THR2` (`THR=2`, `inner=F616`) shares the exact same first 8 CF-aligned coded bytes `338EE621C607A185` as `op_neutral_t0_ch52` (`THR=1`, `inner=F625`) because `pt[0..4] = 20 F6 85 C5 3D` is identical for both `THR=1` and `THR=2`. They diverge starting at CF byte 10 (`B4 08` vs `0A 85`). `OP_THR2` is appended as a newly verified vector in `validation/fresh_bind_validation_results.json` (5,687 exact 29-byte CF matches in `FRESH_BIND_VALIDATION.log`).
- **Failed-CRC packets (1,231 total, `MEASURED`):**
  - On CH52 operational segments (Seg 3: 315 fails; Seg 7: 430 fails), **745 / 745 (100%)** are random noise triggers (`hd > 60` bits from all known frames) at median RSSI `-101..-102 dBm` occurring `6,322–6,324 µs` after a valid operational packet (consistent with receiver re-arm / noise triggers after the `~5,006 µs + 1,312 µs = 6,318 µs` duplicate window).
  - Across all other segments (486 fails), **242** are bit-corrupted near-matches (`hd <= 60` of 240 bits) to the 4 known families (`137 BIND_ACK_RX`, `67 OP_THR2`, `19 OP_THR0`, `17 BIND_PAIRED`, `2 OP_THR1`), and **244** are unidentifiable noise. Zero packets match any 5th protocol family or `EDEDED`.

---

## 3. Transmitter vs. Aircraft Origin (`MEASURED` & `DERIVED`)

- **`BIND_PAIRED` (`207222E45634374D5163E1E7AE21F6`) — TRANSMITTER (`MEASURED`):**
  - Carries `TX_ID = 22 E4 56`, advertised hop table `[52, 55, 77, 81]`, and target `RX_ID = 63 E1 E7`, protected by both inner MODBUS CRC and outer CCITT CRC (identical dual-CRC structure to operational TX control frames).
  - Continuous, un-gated transmission on CH50 (`R102.4 = 0.039–0.067`) at strong RSSI (`-31` to `-48 dBm`, 99.3% zero-bit-error).
- **`OP_THR2` & `OP_THR0` — TRANSMITTER (`MEASURED`):**
  - Carry `op_id = 85 C5 3D = (22 E4 56 + 63 E1 E7) mod 256`, throttle/steering axes, dual CRC, and the back-to-back `41 B = 1,312 µs` duplicate pair (`99.5%–100.0%` on CH52), continuous on CH52 (`R102.4 = 0.021–0.034`) at `-35 dBm`.
- **`BIND_ACK_RX` (`20CADE63E1E7D30000000000003EA0`) — AIRCRAFT (`DERIVED`):**
  - **Autonomously transmitted before TX power-on (`MEASURED`):** In Seg 1, `BIND_ACK_RX` starts at `13:23:35.456 EST` (**5.61 s before** the first `BIND_PAIRED` frame at `13:23:41.062 EST`, with 46 valid `BIND_ACK_RX` frames captured while TX was silent). In Seg 2, `BIND_ACK_RX` starts at `13:24:53.471 EST` (**11.53 s before** the first `BIND_PAIRED` frame at `13:25:04.999 EST`, with 63 valid frames while TX was silent).
  - **Payload & framing:** Carries only `RX_ID = 63 E1 E7` (`pt[3..5]`), lacks `TX_ID` and the hop table, omits the inner CRC-16/MODBUS layer (outer CCITT `3EA0` only), uses a distinct `6,385 µs` (`156.6 Hz`) slot clock independent of the TX's `5,359 µs` (`186.6 Hz`) bind clock, and persists throughout Segs 8–13 while TX is not producing operational frames on CH52.
  - **Refined role:** Rather than being purely a reactive ACK sent only in response to a TX bind beacon, `20CADE63E1E7D30000000000003EA0` is an **autonomous aircraft bind beacon / bind-response frame** broadcast continuously by the aircraft whenever it is in unbound bind mode.

---

## 4. Bind Handshake, Response Timing & Retries (`MEASURED` & `INFERRED`)

1. **Aircraft enters bind mode first (Segs 1 & 2, `MEASURED`):** Aircraft broadcasts `BIND_ACK_RX` (`20CADE63E1E7D30000000000003EA0`) without a duplicate tail at a `6,385 µs` (`156.6 Hz`) single-slot cadence.
2. **TX enters bind mode on CH50 (`MEASURED`):** TX broadcasts `BIND_PAIRED` (`207222E45634374D5163E1E7AE21F6`) continuously on CH50 without a `1,312 µs` duplicate tail (`0.26%` noise-floor hits) at a `5,359 µs` (`186.6 Hz`) cadence. Because the TX already had `RX_ID = 63 E1 E7` paired (or acquired it before its first captured TX frame), zero `EDEDED` unpaired beacons were emitted.
3. **Coexistence & link establishment (Segs 1 & 2, `MEASURED`):**
   - In Seg 1, both frames coexisted on CH50 for **4.88 s** (`13:23:41.062–13:23:46.028 EST`); `BIND_ACK_RX` ceased at `13:23:45.467` and `BIND_PAIRED` ceased **0.56 s** later at `13:23:46.028`, leaving CH50 silent.
   - In Seg 2, both coexisted for **12.27 s** (`13:25:04.999–13:25:17.369 EST`); `BIND_ACK_RX` ceased at `13:25:17.227` and `BIND_PAIRED` ceased **0.14 s** later at `13:25:17.369`, followed by established operational control (`OP_THR2`/`OP_THR0`) on CH52 in Seg 3.
4. **Unbound bind mode (Seg 14, `MEASURED`):** With both devices held in unbound bind mode (`13:34:39–13:34:51 EST`), `BIND_PAIRED` (`1,853` frames, `-35 dBm`, `5,352 µs`) and `BIND_ACK_RX` (`40` frames, `-61 dBm`, `6,500 µs`) continued indefinitely without transitioning to CH52.
5. **Cross-family turnaround (`MEASURED` / `UNRESOLVED`):** Observed `BIND_PAIRED -> BIND_ACK_RX` gaps on CH50 span `2,682–9,291 µs` and `BIND_ACK_RX -> BIND_PAIRED` gaps span `2,656–18,279 µs`, with no fixed deterministic turnaround latency — consistent with two unsynchronized free-running clocks (`5,359 µs` vs `6,385 µs`) where `BIND_ACK_RX` is only intermittently captured during the `102.40 ms` gating window.

---

## 5. Identity & Advertised Frequency Comparison with Prior Captures (`MEASURED`)

Every identity and advertised frequency field is **100% identical** across `AUTO_SCAN_01(20261218-164213).log`, `HOP_CHANNEL_VALIDATION(1).log`, and `FRESH_BIND_VALIDATION.log`:

- **`TX_ID`:** `22 E4 56` (unchanged)
- **`RX_ID`:** `63 E1 E7` (unchanged)
- **Operational ID (`op_id`):** `85 C5 3D = (0x22 + 0x63) mod 256, (0xE4 + 0xE1) mod 256, (0x56 + 0xE7) mod 256` (verified)
- **Advertised hop table (`pt[5..8]` in `BIND_PAIRED`):** `[52, 55, 77, 81]` = `[2452, 2455, 2477, 2481] MHz` (unchanged)
- **Operational resting throttle:** `THR = 2` (5,875 frames) and `THR = 0` (527 frames) here vs `THR = 1` / `THR = 0` in prior captures (minor stick-resting potentiometer variation; `STR = 128`, `aux = 8080`, `flags = 002060` invariant).

---

## 6. Explanation of the `~5.35 ms` and `~6.38 ms` Timing Families (`MEASURED` & `DERIVED`)

| Timing Family | Observed Single-Slot Period | Frame Family & Origin | Duplicate Tail? | Channel Behavior | Interpretation |
|---|---|---|---|---|---|
| **`~5.01 ms`** (`199.6 Hz`) | `5,010 µs` med (`p10=4,856`, `p90=5,185`, `n=4,196`) | `OP_THR2` / `OP_THR0` (TX) | **Yes** (`99.5%–100%`, `1,312 µs`) | Continuous on CH52 (`R=0.02–0.03`) | Operational control schedule (`MEASURED`). |
| **`~5.35 ms`** (`186.6 Hz`) | `5,359 µs` med (`p10=5,295`, `p90=5,408`, `n=3,839`) | **`BIND_PAIRED`** (TX) | **No** (`0.26%` noise) | Continuous on CH50 (`R=0.04–0.07`) | TX bind-mode retry period (`MEASURED`); `+349 µs` longer than operational slot, consistent with a single TX frame + RX listen window (`INFERRED`). |
| **`~6.38 ms`** (`156.6 Hz`) | `6,385 µs` med (`p10=6,346`, `p90=6,601`, `n=179`) | **`BIND_ACK_RX`** (Aircraft) | **No** (`0.0%–0.96%`) | `102.40 ms`-gated on all 6 CHs (`R=0.88–1.00`) | Aircraft bind-beacon slot period (`MEASURED`); 2-slot (`12.7–12.9 ms`) and 3-slot (`19.3–19.4 ms`) multiples confirm genuine `~6.385 ms` periodicity. |
| *Artifact: `~6.32 ms`* | `6,322–6,324 µs` med (`n=648`) | `CRC_FAIL` (`-101..-102 dBm`) | No | Segs 3 & 7 (CH52) only | Receiver-side re-arm/noise trigger following `5,006 + 1,312 = 6,318 µs` duplicate window (`DERIVED`), distinct from `BIND_ACK_RX`. |

*Timing-artifact discipline:* While `5,359 µs` and `6,385 µs` are cleanly separated by frame identity, integer missed-slot harmonics (`2x`, `3x`, `4x`), and zero-error decodes, absolute microsecond jitter (`±60–115 µs`) still reflects CC2652P capture/timestamping variance rather than proven crystal jitter.

---

## 7. Actual Channel Changes vs. Interference-Associated Reception Artifacts (`MEASURED` & `DERIVED`)

- **Global `102.40153 ms` (`100.00149 TU`) phase lock across ALL 12 gated segments (`DERIVED`):**
  - Across **11.5 minutes** (Segs 1, 2, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14), **both** operational secondary-channel captures (`OP_THR2` on CH55/77/81: `R = 0.878–0.949`) **and** `BIND_ACK_RX` captures on **all 6 channels including CH50 and off-table CH63** (`R = 0.884–0.997`) lock to a **single coherent `102.40153 ms` clock** with linear drift `+14.93 ppm` and maximum phase residual `4.92 ms`.
- **Operational channels (Segs 3–7, `MEASURED`):**
  - CH52 is continuous (`R = 0.021–0.034`, `-35 dBm`, 99.97% zero-error). CH55 (`-61 dBm`), CH77 (`-73 dBm`), and CH81 (`-81 dBm`, 0% zero-error) are all `102.40 ms`-gated (`R = 0.878–0.990`) with monotonic RSSI roll-off (`-26` to `-46 dB` vs CH52) — identical to the prior selectivity bleed-through signature.
- **Unbound bind-mode sweep (Segs 8–14, `MEASURED` + `UNRESOLVED`):**
  - **Off-table CH63 (Seg 12)** received **98 valid `BIND_ACK_RX` frames** (`-67 dBm`, 75.5% zero-error, `R = 0.987`, `6,382 µs`), outperforming in-table CH55 (5 valid), CH81 (47 valid, `-74 dBm`), and CH77 (`-73 dBm`). This refutes genuine hopping of `BIND_ACK_RX` across `[52, 55, 77, 81]` and confirms interference-gated reception across the band.
  - **Why `BIND_ACK_RX` is `102.40 ms`-gated even on CH50 (`UNRESOLVED`):** On **none** of `{CH50, CH52, CH55, CH63, CH77, CH81}` was `BIND_ACK_RX` ever received continuously (`R < 0.10`). Its RSSI peaks symmetrically at **CH50 (`-61 dBm`) and CH52 (`-61 dBm`)** and rolls off monotonically across CH55 (`-64`), CH63 (`-67`), CH77 (`-73`), and CH81 (`-74 dBm`). This suggests either (a) the aircraft's true bind-beacon transmit frequency is **offset from CH50** (e.g., **CH51 = 2451 MHz**, halfway between CH50 and CH52, or another adjacent channel / large crystal offset), or (b) the aircraft transmits on CH50 at very low power where CC2652P reception only triggers during the `102.40 ms` perturbation.
  - **Why `BIND_PAIRED` was absent in Segs 8–13 (`UNRESOLVED`):** Zero `BIND_PAIRED` frames (valid or `CRC_FAIL`) appeared on CH52/55/63/77/81 in Segs 8–13, even though `BIND_PAIRED` appeared at `-35 dBm` on CH50 in Seg 14 (45 s later). Possible causes include TX position/power difference during Segs 8–13, lack of a duplicate copy reducing capture probability, or TX bind-mode inactivity during the sweep; this cannot be resolved retroactively without a fixed-geometry sweep.

---

## 8. Bind-State Transitions & Requirements for Claude's HOPDIAG-NG Implementation

1. **Bind-frame framing distinction (CRITICAL, `MEASURED`):**
   - **Operational frames (`OP_*`):** Transmit as a **back-to-back duplicate pair** (`41 B = 1,312 µs` start-to-start, 5-byte PA-off gap) on a host-configurable period (default **`5,003–5,010 µs`**).
   - **TX bind beacons (`BIND_PAIRED` / `BIND_UNPAIRED`):** Transmit as a **SINGLE 36-byte frame (NO `1,312 µs` duplicate)** on **CH50 (2450 MHz)** at a host-configurable bind retry period (default **`5,359 µs`**).
2. **Bidirectional bind state machine (`MEASURED` & `INFERRED`):**
   - **State 1 — Unpaired bind (`EDEDED`):** If no `RX_ID` is stored, broadcast `BIND_UNPAIRED` (`pt[9..11] = ED ED ED`, dual CRC) on CH50 every `~5,359 µs` and listen between TX slots for an aircraft `BIND_ACK_RX` frame (`pt[0]=0x20, pt[1..2]=CA DE, pt[3..5]=RX_ID, pt[6]=D3, pt[7..12]=00..00`, outer CRC-16/CCITT only, **no** inner CRC-16/MODBUS).
   - **State 2 — Paired bind (`RX_ID` known):** Once `RX_ID` is learned (or loaded from config), broadcast `BIND_PAIRED` (`pt[9..11] = RX_ID`, `pt[5..8] = hop_table`, dual CRC) on CH50 every `~5,359 µs` until aircraft `BIND_ACK_RX` ceases (or for a host-configurable confirmation window, observed `0.14–0.56 s` after final `BIND_ACK_RX`).
   - **State 3 — Operational control:** Compute `op_id = bytewise (TX_ID + RX_ID) mod 256`, switch to operational channel schedule (default primary **CH52**, host-configurable), and transmit dual-CRC control frames with the `1,312 µs` duplicate pair every `~5,003–5,010 µs`.
3. **Keep RF schedule & bind-RX channel host-configurable:** Because the aircraft's exact `BIND_ACK_RX` center frequency (CH50 vs CH51/adjacent) and multi-channel hopping under interference remain `UNRESOLVED`, keep both bind-RX listen channel and operational channel traversal host-configurable.
4. **Newly verified implementation vector:** `op_neutral_thr2_ch52` (`20F685C53D028080800020601611CA`, CF-29B `338EE621C607A18565E5B40894D24DA1CC7D6837A1E0F6FB8FBE9665A7`) is documented in `validation/fresh_bind_validation_results.json` while leaving `validation/implementation_test_vectors.json` (8 vectors) untouched.

---

## 9. Minimum Additional Capture Required (`UNRESOLVED` Items Only)

Most protocol framing, bind-packet identities, duplicate-tail rules, and timing families (`5.01 ms`, `5.35 ms`, `6.38 ms`) are now **settled**. Only **one minimal ~2-minute controlled capture** remains to resolve the aircraft's true `BIND_ACK_RX` transmit channel and confirm the `102.40 ms` gating source:

1. **Aircraft-only narrow bind-channel sweep (TX powered OFF, aircraft in bind mode, fixed geometry):** Record **10 s each** at `rxraw 40 75` (`sync cfcfcfcf`) on **CH48, CH49, CH50, CH51, CH52, CH53** (2448–2453 MHz) to find which single channel yields **continuous (`R < 0.15`), zero-error `BIND_ACK_RX`** at peak RSSI (testing whether the aircraft transmits on CH51 or CH50).
2. *(Combined with the previously prioritized fixed-geometry mesh router ON -> OFF -> ON test if convenient, which simultaneously confirms whether the `102.40153 ms` gating vanishes with the nearby router powered off.)*
