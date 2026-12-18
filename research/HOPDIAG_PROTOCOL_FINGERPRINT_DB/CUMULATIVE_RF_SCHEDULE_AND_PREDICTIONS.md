# Cumulative RF-Schedule Analysis & Preregistered Quantitative Predictions

**Captures analysed:** two new cumulative logs (3.6 MB, 24,379 lines; 709 KB, 4,759 lines) plus the earlier 457 KB log (3,074 lines) used only for overlap checking. Raw logs are not committed.
**Decoder pipeline:** `decode_cc2500_fec_interleaved` (bit-reversed PN9 dewhitening, 4x4 deinterleave, K=3 (7,5) Viterbi) + outer CRC-16/CCITT (0x1021) over `E6E7E7E7E7 + pt[0:13]` + inner CRC-16/MODBUS (0xA001) over `pt[5:12]`. `sync cfcfcfcf` captures are realigned by restoring the leading coded bit swallowed by the 1-bit-shifted sync word.
**Machine-readable results:** `validation/cumulative_rf_schedule_results.json`
**Epistemic labels:** `MEASURED` (directly observed), `DERIVED` (computed from measured fields), `INFERRED` (explanation consistent with measurements), `UNRESOLVED` (needs further measurement).
**RF conditions:** the transmitter was moved at various points during these captures; position and distance were **not** held constant. All times are EST (UTC-5).

---

## 1. Cumulative Log Deduplication (`MEASURED`)

| Log | Lines | `@raw` | Relationship |
|---|---:|---:|---|
| 457 KB | 3,074 | 3,005 | Exact line-for-line prefix of the 3.6 MB log (L1–L3074, 12:16:13–12:22:55 PM EST); 0 unique lines |
| 3.6 MB | 24,379 | 24,273 | One continuous session, 12:16:13–12:44:53 PM EST; 0 duplicate lines; 0 backward timestamps; contains the prefix plus 4 new `rxraw` segments (21,268 `@raw`) after a 14 m 43 s idle gap |
| 709 KB | 4,759 | 4,726 | Disjoint continuation session, 12:44:59–12:49:01 PM EST, starting 5.8 s after the 3.6 MB session ended; 0 lines shared with the 3.6 MB log; 4 `rxraw` segments |

**Deduplicated dataset:** 17 `rxraw` segments, **28,999** `@raw` packets, **25,933** dual-CRC-valid; **25,994** `@raw` packets are new relative to the 457 KB log.

## 2. Per-Segment Results (`MEASURED`)

Duplicate classes used below: **class A** = the duplicate copy's `AA E6 E7 E7 E7` is present in the 40-byte tail (≤3 bit errors, searched at any bit offset in raw or realigned bytes 28–40); **class B** = best match ≥5 bit errors (duplicate absent).

| Seg | CH | Sync / squelch | Start EST (dur) | `@raw` | Dual-CRC valid | 0-err / recovered (mean, max err) | Valid RSSI min/p10/med/p90/max | Class A / B | Median Δt after A / after B (µs) |
|---:|---|---|---|---:|---:|---|---|---|---|
| 1–4 | 55, 77, 81, 63* | `e7e7e7e7` / -35 | 12:16:57–12:18:56 (20.7–38.9 s) | 0 each | 0 | — | — | — | — |
| 5 | 52 | `cfcfcfcf` / -75 | 12:19:35 (9.2 s) | 1,724 | 1,615 (93.7%) | 1,615 / 0 | -32/-30/-25/-24/-24 | 1,615 / 0 | 5,004 / — |
| 6 | 55 | `cfcfcfcf` / -75 | 12:19:45 (33.2 s) | 740 | 553 (74.7%) | 438 / 115 (1.56, 8) | -68/-50/-50/-49/-47 | 530 / 23 | 5,006 / — |
| 7 | 77 | `cfcfcfcf` / -75 | 12:20:49 (9.3 s) | 258 | 206 (79.8%) | 163 / 43 (1.60, 3) | -70/-65/-65/-64/-63 | 198 / 8 | 5,010 / — |
| 8 | 81 | `cfcfcfcf` / -75 | 12:21:20 (61.1 s) | 10 | 0 | — (2 fails ≥70% bit match) | all: med -86 | — | — |
| 9 | 63* | `cfcfcfcf` / -75 | 12:22:41 (13.4 s) | 273 | 201 (73.6%) | 162 / 39 (1.56, 3) | -52/-52/-50/-49/-48 | 193 / 8 | 5,007 / — |
| 10 | 52 | `cfcfcfcf` / -75 | 12:39:04 (135.0 s) | 20,017 | 18,076 (90.3%) | 17,672 / 404 (2.00, 14) | -88/-63/-52/-47/-28 | 16,405 / 1,671 | 5,003 / 5,455 |
| 11 | 55 | `cfcfcfcf` / -75 | 12:41:53 (13.7 s) | 0 | 0 | — | — | — | — |
| 12 | 55 | `cfcfcfcf` / -75 | 12:42:40 (73.4 s) | 873 | 759 (86.9%) | 546 / 213 (1.93, 10) | -84/-58/-55/-54/-51 | 0 / 759 | — / 5,420 |
| 13 | 63* | `cfcfcfcf` / -75 | 12:44:22 (31.6 s) | 378 | 307 (81.2%) | 199 / 108 (2.30, 9) | -91/-75/-65/-54/-52 | 0 / 307 | — / 5,453 |
| 14 | 77 | `cfcfcfcf` / -75 | 12:45:42 (66.1 s) | 331 | 251 (75.8%) | 143 / 108 (1.51, 4) | -87/-75/-74/-73/-70 | 231 / 13 (+7 marginal) | 5,005 / — |
| 15 | 81 | `cfcfcfcf` / -75 | 12:47:02 (40.9 s) | 75 | 60 (80.0%) | 0 / 60 (5.37, 14) | -82/-80/-79/-76/-75 | 8 / 45 (+7 marginal) | — |
| 16 | 40* | `cfcfcfcf` / -75 | 12:47:54 (27.9 s) | 0 | 0 | — | — | — | — |
| 17 | 52 | `cfcfcfcf` / -75 | 12:48:34 (24.5 s) | 4,320 | 3,905 (90.4%) | 3,856 / 49 (1.76, 8) | -77/-59/-47/-30/-28 | 3,642 / 263 | 5,004 / 5,457.5 |

\*Off-table channels, not in the advertised `[52, 55, 77, 81]`.

**Classifier correction (`MEASURED`):** an exact substring search for `AA E6 E7 E7` undercounts duplicates when the duplicate's preamble byte is bit-corrupted (for example `2A` or `8A`) while `E6 E7 E7 E7` is intact. With the bit-tolerant classifier, seg 14 (CH77) is 231/251 = 92.0% class A (the substring test gave 51.8%), and seg 5 (CH52) is 1,615/1,615 = 100% class A.

### 2.1 Time-resolved RSSI and reception changes (`MEASURED`)

- **Seg 10 (CH52, 135 s):** no packets for 0–15 s; -31..-28 dBm at 15–20 s; -56..-63 dBm at 20–35 s; -48..-49 dBm at 40–55 s; -55..-59 dBm at 55–105 s (except -47 dBm at 65–70 s); -47..-48 dBm at 105–135 s.
- **Seg 12 (CH55):** no packets 0–15 s, 4 packets 15–30 s, then 62–124 packets per 5 s at -55..-59 dBm from 30 s.
- **Seg 13 (CH63):** median swings -54 → -71 → -60 → -70 → -57 → -76 dBm across 5 s bins; zero-error fraction falls to ~6.5% in the last bins.
- **Seg 14 (CH77):** no packets for the first 40 s, then median -74 dBm.
- **Seg 17 (CH52):** -30 dBm (0–3 s) → -50..-52 (3–12 s) → -47..-48 (12–21 s) → -40 dBm (21–24.5 s).

These swings are consistent with the reported transmitter movement; they prevent treating cross-segment RSSI differences as constant-geometry channel-power ratios.

### 2.2 Plaintext (`MEASURED`)

All 25,933 valid frames have `pt[0]=0x20`, `pt[2..4]=85 C5 3D`, `pt[6..7]=80 80`, `pt[8]=128`, `pt[9..11]=00 20 60`. There are 41 distinct plaintexts, differing only in throttle `pt[5]` and its dependent CRC bytes (thr=1: 24,796; thr=0: 708; thr=17: 256; thr=7: 56; others 117). No channel-dependent field or hop counter is present. No bind-format (CH50-type) frames appear.

## 3. Mode A and Mode B Timing (`MEASURED`) and Timing Uncertainty (`UNRESOLVED`)

### 3.1 Observed measurements (retained)

- **Mode A:** duplicate copy present in the tail; interval to the next packet median **5,003–5,010 µs** (segs 5, 6, 7, 9, 10, 14, 17).
- **Mode B:** duplicate copy absent; interval to the next packet median **5,420–5,458 µs** (seg 10: 5,455; seg 12: 5,420; seg 13: 5,453; seg 17: 5,457.5).
- Mode B occurs as: (a) the first **110** valid packets of seg 10 (12:39:22 PM EST, 647.7 ms, median Δt 5,463 µs, median RSSI **-31 dBm**), (b) short runs of mostly 1–3 packets within otherwise Mode-A CH52 traffic in segs 10 and 17, and (c) **100%** of seg 12 (CH55) and seg 13 (CH63).
- Transition intervals: A→B median 5,008 µs (seg 10) / 5,009 µs (seg 17); B→A median 5,454 / 5,461.5 µs.
- **Phase accumulation (`DERIVED`):** for class-B runs bounded by class-A packets, the span from the preceding to the following class-A packet exceeds `(run_len+1) × 5003 µs` by a median of **440 / 897 / 1,328 / 1,674 / 2,303 µs** for runs of length 1–5 (seg 10) and **473 / 880 / 1,401 / 1,584 µs** for runs of length 1–4 (seg 17). Control spans across a single class-A packet: -4 / -5 µs. The offset therefore persists after the run instead of cancelling.

### 3.2 Transmitter scheduling vs. receiver artifacts

The measurements above describe what the sniffer recorded. They do **not** by themselves establish that the transmitter changed its schedule. Candidate explanations that remain open:

**Transmitter-side candidates (`UNRESOLVED`):**
1. The TX omits the duplicate and lengthens the slot by ~420–450 µs (for example link-state, retry, listen-window or coexistence behaviour).
2. The TX changes its slot period under some other condition.

**Receiver-side artifact candidates (`UNRESOLVED`):**
1. Sync-word correlator triggering at a different bit or time offset for weaker or interfered signals, shifting both the reported timestamp and the 40-byte window.
2. Capture-window placement that leaves the trailing duplicate outside the 40 bytes. Weakening evidence: class-B tails in segs 10 and 17 contain non-zero, noise-like bytes rather than zeros, and class-B frames decode at the same bit alignment as class-A frames. This does not exclude the explanation.
3. FIFO/ISR or timestamp latency that depends on signal level, AGC state or acceptance path.
4. AGC gain-step or re-arm timing interacting with a periodic external ~102.400 ms signal.
5. Detection of the trailing duplicate instead of the leading copy. A +1,312 µs offset would be expected for this specific variant, while ~+450 µs is observed, so this variant is not supported; other copy-selection variants are not excluded.

**Links between Mode B and reception conditions (`MEASURED`):** in seg 10, class-A median RSSI is -51 dBm vs. class-B -63 dBm; in seg 17, -47 vs. -63 dBm. Viterbi-recovered fraction is 0.4% / 0.3% for class A vs. 20.2% / 14.1% for class B. On A→B transitions the RSSI drops ≥10 dB in 479/844 (seg 10) and 94/133 (seg 17) cases, but stays within ±3 dB in 350/844 and 35/133. Counterexample: the initial seg 10 class-B run occurs at -31 dBm. These associations are compatible with both transmitter-side and receiver-side explanations.

**Status:** the physical origin of Mode A ↔ Mode B is **`UNRESOLVED`**. Independent corroboration is required before any TX-side timing change can be treated as established: a second independent receiver/SDR with its own timestamps recording the same transmissions, or an RF-envelope capture (oscilloscope, power detector or logic analyser on a detector output).

### 3.3 Implication for HOPDIAG-NG implementation

Packet period, duplicate enable, duplicate spacing and channel schedule must remain **host-configurable**. The Mode A values (~5,003 µs period, duplicate start-to-start +1,312 µs) are the observed defaults. Mode B (~5,420–5,458 µs, no duplicate) must **not** be treated as a proven transmitter requirement. `validation/implementation_test_vectors.json` is unchanged by this analysis.

## 4. ~102.400 ms Periodicity (`MEASURED`; cause `UNRESOLVED`)

- Non-CH52 segments show bursts repeating at **102.395–102.410 ms** with Rayleigh R = **0.973–0.992**: seg 6 CH55 (102.395, 0.9915), seg 7 CH77 (102.395, 0.9729), seg 9 CH63 (102.400, 0.9912), seg 12 CH55 (102.400, 0.9821), seg 13 CH63 (102.405, 0.9752), seg 14 CH77 (102.410, 0.9786), seg 15 CH81 (102.400, 0.9783).
- On CH52, gaps > 8 ms are **not** periodic at 102.400 ms (R = 0.020 seg 10, 0.089 seg 17), but class-B packets are moderately concentrated at 102.400 ms (R = 0.629 seg 10, 0.798 seg 17).
- CH52 class-B fraction in 5 s bins is 10–18% where the class-A median RSSI is -47..-49 dBm, and 1.5–4% where it is -53..-63 dBm; seg 17 at -30 dBm: 0.4%.
- A mesh Wi-Fi router is reported near the capture computer. This is one candidate source of a periodic 2.4 GHz signal, alongside other emitters, receiver AGC/detection behaviour, and a periodic transmitter-side excursion. **No cause is attributed in this report.**

## 5. Hypothesis Assessment

- **Equal-power round-robin hopping across `[52, 55, 77, 81]`:** not supported (`DERIVED`). CH52 reception is continuous at ~5 ms slots without periodic 102.4 ms dropouts; off-table CH63 behaves like in-table CH55 (including 100% class B in segs 12/13); all 60 valid CH81 frames needed Viterbi correction (median -79 dBm); off-table CH40 and the -35 dBm squelch windows recorded 0 packets.
- **Continuous primary-channel operation on CH52:** consistent with the bulk of CH52 energy (`INFERRED`), but cross-channel comparisons are confounded by transmitter movement.
- **Cause of non-CH52 ~102.400 ms bursts and CH52 class-B excursions:** `UNRESOLVED`.

## 6. Controlled Measurement Plan

### Priority 1 — Fixed-geometry mesh-router ON / OFF / ON (A-B-A)

1. Clamp the TX and sniffer motionless; position so CH52 reads **-45 to -50 dBm**. Keep the aircraft RX state constant and record it (if the RX is OFF, also check CH50; see Priority 2).
2. In each router state run, without moving anything: **CH52 (20 s) → CH55 (15 s) → CH63 (15 s, off-table) → CH77 (15 s) → CH81 (15 s) → CH40 (15 s, off-table) → CH52 (20 s)**, `sync cfcfcfcf`, `rxraw 40 75` (~115 s per state).
3. States: **router ON** (baseline) → **router OFF** (remove router power, wait ≥30 s) → **router ON** (restore, wait ≥60 s). Total ≈ 7 minutes.
4. Record router state, channel order and timestamps in the log markers.

### Priority 2 — Aircraft RX-state test with bind-fallback check

The transmitter may **return to its binding/startup state** (for example CH50 bind beacons) when the aircraft RX is powered off, instead of staying on CH52.

1. Same fixed geometry, router state fixed.
2. RX ON and bound: CH52 for 15 s.
3. Power the RX OFF: CH52 for 15 s. **If CH52 falls silent or changes character, immediately capture CH50 for 10 s**, then CH52 for 10 s.
4. Power the RX ON again and allow rebinding: CH50 for 5 s, then CH52 for 15 s.
5. Classify the outcome as one of: TX remains on CH52 with RX off; TX reverts to CH50 bind/startup state; TX silent or on another channel.

### Priority 3 — Independent timing corroboration

Record CH52 for ≥30 s at fixed geometry simultaneously on a second independent receiver/SDR (or RF-envelope detector), and compare inter-packet intervals and duplicate presence packet by packet. This is the check needed to decide whether Mode B is transmitter-side or receiver-side.

## 7. Preregistered Quantitative Predictions (before the next captures)

| Mechanism | Condition | Predicted observable and threshold |
|---|---|---|
| **M1** Ambient ~102.400 ms router/beacon gating + front-end selectivity bleedthrough | Router ON | Non-CH52 bursts period 102.30–102.50 ms with R ≥ 0.85; CH55 dual-CRC valid rate ≥ 5/s; CH63/CH55 valid-rate ratio 0.3–3.0; CH40 dual-CRC valid ≤ 2; CH52 gaps > 8 ms at 102.400 ms R ≤ 0.25 |
| | Router OFF | Non-CH52 (CH55, CH63, CH77, CH81) valid rate ≤ 20% of the router-ON rate; if any bursts remain, R ≤ 0.50; CH52 class-B 102.400 ms concentration R ≤ 0.30; CH52 Mode-A slot period unchanged at 4,990–5,020 µs |
| | Router ON restored | Router-ON criteria reproduced |
| **M2** Receiver timestamp / sync / detection / AGC artifact, no external periodic emitter | Router OFF | If non-CH52 ~102.400 ms bursts or CH52 class-B periodicity persist with R ≥ 0.70 and return identically when the router is restored, the router is not the cause; receiver-internal, other-emitter or TX-side periodic causes remain open |
| | Independent receiver (Priority 3) | If the second receiver reports ~5,003 µs spacing with the duplicate present for packets the CC2652P reports as class B, Mode B is a CC2652P capture/timestamp artifact |
| | Added attenuation, TX state unchanged | If class-B fraction changes monotonically with attenuation, a receiver detection/AGC artifact is supported |
| **M3** Actual TX hopping or periodic TX-side ~102.400 ms excursion | Router OFF, fixed geometry | Non-CH52 bursts persist at ≥ 50% of the router-ON valid rate with burst R ≥ 0.70 |
| | In-table vs. off-table | If genuine channel-selective TX, off-table CH63 and CH40 dual-CRC valid rates ≤ 10% of the weakest in-table secondary channel (CH55/CH77/CH81) |
| | CH52 timeline | Gaps > 8 ms on CH52 phase-locked at 102.400 ms with R ≥ 0.50, or periodic absences matching secondary-channel bursts |
| | Payload | Any channel-dependent plaintext field |
| **M4** Aircraft RX-ACK / link-state driven Mode B, or bind fallback | RX ON, bound | CH52 class-B fraction = baseline from Priority 1 |
| | RX OFF, TX stays on CH52 | If Mode B is RX-ACK driven, CH52 class-B fraction changes by ≥ 10 percentage points (or Mode B disappears) vs. RX ON; no CH50 bind-format frames |
| | RX OFF, TX reverts to bind | CH52 valid rate < 5% of the RX-ON rate, and CH50 shows bind/startup beacons (TX_ID `22 E4 56` or paired form, hop-table bytes) |
| | RX ON again | Operational CH52 traffic resumes after rebind; class-B fraction returns to the RX-ON baseline within ±5 percentage points |

Outcomes that satisfy none of the rows, or satisfy rows from several mechanisms, leave the question `UNRESOLVED` and should be reported as such.

## 8. Remaining Uncertainties

1. Constant-geometry RSSI/BER ratios between CH52, in-table CH55/CH77/CH81 and off-table CH63/CH40.
2. Whether the ~102.400 ms periodicity depends on the nearby mesh router.
3. Whether Mode B is transmitter-side or a receiver artifact.
4. Whether the TX stays on CH52 or returns to bind when the aircraft RX is off.
5. Whether a fresh bind can park the TX on a channel other than CH52.
