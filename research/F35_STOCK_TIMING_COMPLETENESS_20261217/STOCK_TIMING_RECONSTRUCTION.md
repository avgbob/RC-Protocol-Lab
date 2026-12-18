# Stock SAYZON F35 Transmission Schedule Reconstruction

**Investigation scope:** Independent extraction of over-the-air timing schedules from raw stock TX1 (`08 00 92`) and TX2 (`08 00 B1`) captures, cross-checked against MultiProtocol V11/V13 firmware, Dec 14/17 timing calibrations, and SGF22-family stock captures.
**Generator:** `scripts/analyze_stock_timing.py` -> `data/stock_timing_reconstruction.json`, `data/tx1_tx2_per_file_timing.csv`, `STOCK_V11_V13_TIMING_COMPARISON.csv`.

---

## 1. Measurement Provenance: Over-the-Air vs. XN297Dump Timestamps vs. Inferred Quantities

Every timing figure in this investigation is classified by physical observability:

| Category | Source in Raw Logs | What It Actually Measures | Known Measurement Limits |
|---|---|---|---|
| **Genuine over-the-air fixed-channel intervals** `[Measured]` | Fixed-channel `RX: NNNus C=... Enhanced pid=... P(9)=...` lines in `1196_33471553` (31 TX1 files, 100,342 flight packets + 9,074 bind packets) and fixed-channel portion of `1231_36495741_TX2_AUTO` (29,547 packets on CH12/CH9) | Hardware timer (`TCNT1 >> 1`, 0.5 µs tick truncated to 1 µs) elapsed between consecutive NRF24L01 `RX_DR` detections on a **single fixed RF channel** | Serial print latency blinds the sniffer to aircraft ACK replies arriving ~490 µs after a TX packet unless the TX packet itself was missed. `Bad CRC` and `P(0)`/`P(1)` lines reset `time`. |
| **XN297Dump AUTO Phase-3 detection timestamps** `[Measured — Tool Artifact]` | `Channel order:` summary blocks and `RX on channel: ... Time: ...` lines in `TX1_080092_XN297Dump_AUTO` and `TX2_0800B1_XN297Dump_AUTO` | Time-to-first-detection after sequential channel retuning inside `XN297Dump_callback()` | **Never treated as primary timing or order evidence.** Subject to the documented Phase-3 `packet_count` carry-over defect (`research/UPSTREAM_MOD4_CENSUS/xn297dump_auto_audit/`), the `190ebaef` index-0 omission bug, channel-retuning latency, and missed-dwell aliasing. |
| **Derived inter-channel & full 8-slot schedules** `[Derived]` | Algebraic decomposition of measured `intra` (`pkt1 -> pkt2`) and `t7` (`pkt2 -> next tour pkt1`) / `t8` (`pkt1 -> next tour pkt1`) | Average inter-channel spacing `inter = (tour - 4 * intra) / 4` across the 4 channel hops per tour | Fixed-channel sniffers cannot individually separate the 4 inter-channel gaps within one tour; they measure the exact sum of the 7 non-observed intervals (`t7`) and its jitter (`SD = 4.81 µs` on TX2, ruling out large per-hop asymmetry). |

---

## 2. Reconstructed Stock TX1 (`08 00 92`) and TX2 (`08 00 B1`) Schedules

### 2.1 Primary Measurements `[Measured]` & Derived Inter-Channel Intervals `[Derived]`

| Metric | Stock TX1 Quiet (`08 00 92`, Oct 2–3) | Stock TX1 ACK-Active (`08 00 92`, CH24 replies) | Stock TX2 Quiet (`08 00 B1`, Dec 16 AUTO) | MultiProtocol V11/V13 Nominal | MultiProtocol V11/V13 Physical On-Air (`792be49b` D3) | HOPDIAG 3.4.1 Stock-Like (Exp D) |
|---|---:|---:|---:|---:|---:|---:|
| Sample size (`intra` / `t7`) | 37,696 / 32,523 | 6,650 / 5,734 | 13,635 / 11,596 | Source constant | D3 calibrated | Source constant |
| **`pkt1 -> pkt2` (within-dwell)** `[Measured]` | **3,968.0 µs** | **3,979.0 µs** plateau (3,974.0 µs ±300-line pool) | **3,969.0 µs** (mean 3,969.1, SD 4.05) | 3,970.0 µs | **3,962.0 µs** (`179 - 187 = -8 µs`) | 3,968.0 µs |
| **`pkt2 -> next tour pkt1` (7 slots)** `[Measured]` | **27,855.0 µs** | **27,843.0 µs** plateau (27,848.0 µs pool) | **27,865.0 µs** (mean 27,864.9, SD 4.81) | 27,790.0 µs | **27,798.0 µs** | 27,856.0 µs |
| **Full 8-slot tour (`pkt1 -> pkt1`)** `[Measured]` | **31,823.0 µs** (range 31,815–31,827 µs) | **31,822.0 µs** (unchanged) | **31,834.0 µs** (`n = 1,868`) | **31,760.0 µs** | **31,760.0 µs** | **31,824.0 µs** |
| **Derived `pkt2 -> next ch pkt1`** `[Derived]` | **3,987.75 µs** | **3,976.75 µs** after anchor; 3,987.75 µs others | **3,989.50 µs** | 3,970.0 µs | **3,978.0 µs** | 3,988.0 µs |
| **Inter minus intra asymmetry** `[Derived]` | **+19.75 µs** | **-2.25 µs** on anchor dwell | **+20.50 µs** | 0.0 µs | **+16.0 µs** | +20.0 µs |
| **Tour delta vs. MPM (31,760 µs)** `[Measured]` | **+63.0 µs** (+1,984 ppm) | **+62.0 µs** (+1,952 ppm) | **+74.0 µs** (+2,330 ppm) | 0.0 µs | 0.0 µs | +64.0 µs (+2,015 ppm) |
| **Bind `A0` / `A1` period** `[Measured]` | **15,911.0 µs** (`n=9,022`) / **15,910.0 µs** (`n=52`) | N/A | Not captured | 15,910.0 µs | 15,910.0 µs | 15,910.0 µs |

### 2.2 Key Structural Findings `[Measured]` / `[Derived]`

1. **Single master frame clock governs both bind and flight:** Stock TX1's bind period (`15,911.0 µs`, `n = 9,022`) is **exact half-tour** (`2 * 15,911.0 = 31,822.0 µs`, matching flight tour `31,822–31,823 µs` to within 1 µs) `[Measured]`. Across the `A0 -> A1 -> flight` transition (`Pasted text(20261002-034930).txt`, lines 756–770), the TX sends ~14 `A1` packets at `15,910 µs` intervals and enters flight with continuous 2-bit Enhanced PID rollover (`pid=2 -> 3 -> 0`) `[Measured]`.
2. **Inter-channel hop overhead (~20 µs) exists in BOTH stock and physical MultiProtocol:** In stock TX1/TX2, every second slot (`pkt2 -> next ch pkt1`) is **~20 µs longer** than the within-dwell slot (`pkt1 -> pkt2`: `3,968–3,969 µs` vs. `3,988–3,990 µs`) `[Derived]`. Dec 17 calibration `792be49b` (Experiment D3, `C=0` vs. `C=1`) proved that production MultiProtocol V11/V13 *also* has a **+16 µs on-air asymmetry** (`3,962 µs` intra-dwell vs. `3,978 µs` inter-channel) because `XN297_RFChannel()` delays `pkt1` launch by `+8 µs` relative to `pkt2` (`187 µs` vs. `179 µs` after SEND entry) `[Measured]`. Thus, the real physical timing difference between stock and V13 is **not** "asymmetric vs. uniform," but a **+63 to +74 µs/tour (+2,000 ppm) slower master tour period** plus a minor **+4 µs** extra hop asymmetry.
3. **Long-term thermal/crystal drift:** Across 35 hours of Oct 2–3 TX1 captures, full tour duration drifted smoothly from `31,815 µs` to `31,827 µs` (**~380 ppm**) `[Measured]`. Across two physical stock transmitters (TX1 `31,823 µs` vs. TX2 `31,834 µs`), unit-to-unit spread is **11 µs/tour (~345 ppm)** `[Measured]`.
4. **Newly identified response-dependent `pkt2` shift (+11 µs, tour unchanged):** In TX1 captures where the aircraft is powered on and replying on CH24 (`032825`, `144955`, `152421`), `pkt1 -> pkt2` steps up by **+11.0 µs** (from `3,968.0 µs` to `3,979.0 µs`) and `t7` shrinks by the exact same **-11.0 µs** (`27,854.5 -> 27,843.0 µs`), keeping the full tour **completely unchanged at `31,822.0 µs`** `[Measured]`. See `STOCK_ADAPTATION_EVIDENCE.md`.
5. **Covariate independence:** Across all 100,342 TX1 and 29,547 TX2 packets, no timing dependence was found on physical RF channel (`CH24` vs. `CH28`, `CH12` vs. `CH9`), 15-tour sequence slot (`0.4–1.0 µs` spread), Enhanced PID, or stick/switch payload changes `[Measured]`. See `STOCK_V11_V13_TIMING_COMPARISON.csv`.

---

## 3. Cross-Family Stock Timing Comparison (SGF22, J20, T28, CX-10) `[Measured]`

Independent extraction across the 17 primary stock captures in `research/UPSTREAM_MOD4_CENSUS/NEWLY_RECOVERED_PRIMARY_CAPTURES/` (`data/stock_timing_reconstruction.json`):

| Protocol / Capture | Family | Intra-Dwell / Small Interval (median) | Tour / Return Interval (median) | Dwell Structure & Timing Relation |
|---|---|---:|---:|---|
| **SAYZON F35 (TX1 / TX2)** | SGF22-F35 | **3,968–3,969 µs** | **31,823–31,834 µs** (4 ch x 2 pkts) | 2 pkts/ch; ~31.8 ms tour; RX timeout/dwell ~40–44 ms (> T_tour) |
| **SGF22 / T28 / F22 stock** (`655_31052922`, `655_31069818`, `944_15003015`) | SGF22 | **1,549–1,551 µs** | **36,264–46,987 µs** (MPM `SGF22_PACKET_PERIOD = 11,950 µs`, 4-pkt burst at 1,550 µs) | 4-pkt burst per 11.95 ms channel visit (1,550 µs spacing); full 4-ch tour ~47.8 ms |
| **J20 stock** (`1097_19523986`, `1097_19524056`, `801_10367910`) | SGF22-J20 / J20 | **1,547–1,548 µs** (SGF22-J20); **8,150 µs** (`801` J20) | **44,767–45,101 µs** (SGF22-J20); **24,457 µs** (`801`) | SGF22-J20 shares the 1,550 µs burst / ~45–47 ms tour structure; `801` J20 is 3-ch x 8.15 ms |
| **Hexwell / CX-10-lineage** (`542_hexwell`, `1120_Pencilvestr`, `1103_su35`) | CX-10 / out-of-family | **4,160 µs** (Hexwell); **9,861–9,887 µs** (`1120`); **7,785 µs** (`1103`) | **42,218 µs**; **39,495–39,566 µs**; **21,742 µs** | 1 pkt/ch or 2 pkt/ch depending on MCU; tour ~22–42 ms |

**Cross-family takeaway `[Derived]`:** SGF22-F35 is distinct from classic SGF22/F22/J20 (1,550 µs 4-packet bursts, ~47.8 ms tour) in adopting a slower 3,968/3,988 µs 2-packet dwell and 31.8 ms tour with bidirectional Enhanced-ShockBurst ACK/telemetry. We do **not** assume shared receiver timeout constants across XN297 protocols; however, the existence of ~32–48 ms tours across this family shows that `T_dwell > T_tour` is a common low-cost MCU design pattern whenever receiver scan timers are set conservatively (~40–50 ms) to tolerate multiple missed packets before hopping.
