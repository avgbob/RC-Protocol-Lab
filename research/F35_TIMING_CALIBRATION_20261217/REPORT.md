# SAYZON F35 on MultiProtocol (SGF22 F35): TX-completion and receive-window timing calibration

Campaign of 14 and 17 December 2026, IRX4 Plus (STM32F103 + nRF24L01 emulating the XN297), FrSky Q X7, SAYZON F35 aircraft with the EDF motor physically disconnected.

**What this report decides:** whether the V13 timing constants need to change. They do not. The same four constants are in the upstream candidate of PR #1231 (fork commit `53c42b2f`), which this report does not change. W520, P95, D600 and R700 are retained. **Which measurement it rests on:** first-check success of the TX-complete flag (TX_DS) as a function of the scheduled check time, on the bench, for three firmware builds.

## How to read this report

Every statement carries one of three labels:

| Label | Meaning |
|---|---|
| **[Measured]** | Read directly from bench data in `data/`, recomputed by the scripts in `analysis/`, with the exclusions listed in section 10 |
| **[Derived]** | Computed from measured quantities with a stated model or assumption. Correct only as far as that assumption holds |
| **[Untested]** | An explanation or prediction that no experiment here has checked |

All times are MCU-side times from the STM32 timer (0.5 µs ticks) or `micros()`. None of them is an over-the-air time. "TX_DS seen" means the firmware read the radio's STATUS register over SPI and found the flag set. It does not mean the packet ended at that moment.

**Time origins:**
- **W, P, D:** measured from the scheduled SEND deadline. That is the value the MultiProtocol scheduler adds callback return values to (`OCR1A += next_callback`).
- **Launch (trigger):** the end of the payload write to the radio, measured from the SEND callback's entry. CE is held active on the IRX4 Plus (`NRF_CE_on/off` are empty), so the radio starts its TX sequence when the payload write completes.
- **Lateness:** callback entry minus its deadline. About 1–2 µs in every build measured here.

## 1. Summary

1. **[Measured] Completion edge.** All three builds show a two-step completion curve. The second packet of each pair completes about 8 µs before the first.

   | Build | Date | Second packets, 50 % → 100 % | First packets, 50 % → 100 % |
   |---|---|---|---|
   | f35cal 4 r6, the current calibration build (D3) | 17 Dec | W ≈ 496 → 501 | W ≈ 504 → 509 |
   | f35cal 4 r3 (D1) | 17 Dec | W 496 → 500 | W 504–505 → 508 |
   | Dec 14 binary | 14 Dec | below W490 → W495 | W495–500 → W502 |
   | Dec 14 binary, rerun | 17 Dec | (same as 14 Dec, within 1–4 points per W) | (same) |

2. **[Measured] The 8 µs first/second difference is the RF_CH register write.**
   - The launch moves by 8 µs: median 187 µs (first packets) against 179 µs (second packets).
   - Rewriting the *unchanged* channel on second packets (C=1) moves their launch to 187 µs and their completion edge onto the first packets' edge, to the microsecond.
   - The hop jump and the hop order (V13 or V11 table) make no difference.
3. **[Measured] Launch to completion is constant.** The completion edge minus the launch is 318 µs at the 50 % point and 322 µs at 100 %, for both packet classes and with or without the redundant write. Section 5.4 explains why the true value is closer to 316 µs.
4. **[Measured] The later edge follows the firmware, not the bench.**
   - **Design:** A–B–A on one aircraft, one identity and one setup, within 12 minutes (01:48–02:01 UTC): current calibration firmware (A), the exact Dec 14 binary (B), then A again.
   - **A1 and A2 agree within 0.4 points** at every W.
   - **B reproduces the Dec 14 curve.**
   - **Supply was stable:** the MCU supply read 3.282–3.286 V across A1 and A2.
   - **Size of the shift (r6 later than B):** about 5 µs on the pooled 50 % point, about 7–8 µs per class at the 50 % point of second packets, and 6–9 µs at the 100 % points.
5. **[Derived] The compiled code accounts for about two thirds of the shift.**
   - **Method:** the three ELF files were executed in a Cortex-M3 emulator from callback entry to the launch.
   - **Extra instructions in r6:** 144 more than the Dec 14 binary before a first-packet launch, and 116 more before a second-packet launch.
   - **Time model:** a two-constant model fitted to r6's own launch medians, and validated on the C=1 measurement it was not fitted to (predicted 187.0 µs, measured 187 µs).
   - **Result:** 4.2–5.6 µs of the shift is explained. The SPI byte count is identical in the two builds, and the lateness differences cancel.
   - **[Untested]** The remaining roughly 2–3 µs is unexplained.
6. **[Derived, untested on hardware] Production V13** executes 298 fewer instructions than r6 before a first-packet launch, and 270 fewer before a second-packet launch. Its first-check callback reaches the STATUS read 76 instructions sooner.
   - **Predicted completion:** 7.2–8.8 µs earlier than r6 (before production's own lateness, which was not measured). That puts its first-packet 100 % point near W500–502.
   - **Margin at W520:** about 18–20 µs, the same margin the Dec 14 calibration reported.
   - **Not measured:** production V13 was not run on the bench in this campaign.
7. **[Measured] W520 zero-failure record.**
   - **Total:** 134,000 fixed-W520 cold slots across four builds and two days, with 0 missed first checks and 0 timeouts.
   - **Instrumented f35cal 4 builds alone (the slowest timing):** 64,000 slots, 32,000 per packet class. The one-sided 95 % upper bound on the miss rate is 9.4 × 10⁻⁵ per class.
8. **[Measured] Receive window.**
   - **RX enable:** moving the first check and RX enable from 520 to 600 or 650 µs loses no replies (paired +0.3 and +1.5 points, t 0.4 and 0.8). At 700 µs reception collapses (−78 points). D600 therefore sits 50–100 µs inside that cliff.
   - **Reply detection:** the reply's RX_DR flag is first visible 930–940 µs after SEND entry, and in every probe from 950 µs on. The R700 window closes about 270 µs later.
   - **Shorter window:** R450 lost 2.7 points (t −2.2, 6 pairs).
9. **[Measured, this configuration only] Standby start broke the link.**
   - **What happened:** one condition (K=1) left the radio powered in TX standby between slots, with CE held active, instead of powering it down. In both requests that ran it first, and in a dedicated test, the aircraft stopped acknowledging from the first packet of that run.
   - **After the run:** the aircraft stayed silent through the following check. The operator saw it reconnect without a rebind about a minute later; the bridge's next link check, slightly earlier, still found it silent and ran the HOPDIAG bind.
   - **Consequence:** no standby-versus-power-down timing comparison exists. Section 7 gives the scope of this result.
10. **[Measured once, mechanism untested] Scheduler timer-wrap stall (Dec 14).**
    - **What was seen:** with 20 µs polling (P=20), 243 packet periods stretched by one full 16-bit timer wrap (+32,772 µs).
    - **Proposed mechanism [Untested]:** a race in the upstream main loop when the next deadline equals the current timer count (`diff == 0`).
    - **Effect on production:** none of P95, D600 or W520 is close to it.

## 2. Method lineage

### 2.1 Pascal's method (MultiProtocol issue #1145, 31 July 2026)

**How it works:**
1. Put a counted wait loop on the radio's "packet sent" flag after the payload write.
2. Raise the fixed delay until the count is zero.
3. Comment the loop out and keep the fixed delay.

Several upstream XN297-emulation protocols (SGF22, Kamtom, XK, FX) ship the loop commented out for this reason.

**Strengths:**
- Simple.
- Needs no host tools.
- Measures the real hardware path.

**Limits:**
- **Resolution:** one loop iteration.
- **No distribution:** the delay is "zero waits on the slots observed", not a margin.
- **No separation:** packet classes or causes cannot be told apart.
- **Rebuild per step:** every change needs a rebuild and reflash.
- **No direct test of the cost of polling during TX.**

### 2.2 f35cal 3, the calibration console of 14 Dec (source `36d77b8`, binary `733174ff…`)

f35cal 3 kept the same quantity: does the flag show set at the first check? It made that quantity programmable and statistical.

**What it measured:**
- **Live parameters:** W (first check), P (poll interval), D (deadline) and R (RX window) are set over USB, with no rebuild.
- **Histograms and counters:** detection histograms, timeouts, reply counts per hop position, scheduler lateness and slack.
- **Interleaved comparisons:** paired, alternating runs separate real effects from environmental drift. Reception drifted between 0.74 and 0.84 on the bench.
- **Spin mode (P=0):** gives the completion distribution directly.

**Safety:**
- K stop.
- Host-loss and heartbeat restore of the defaults.
- Strict parameter bounds.
- A bridge process that queues requests, restores and verifies the defaults after every request, and stops on scheduler anomalies.

**What it found:**
- **The completion edge:** section 1, row 1.
- **Polling cost:** continuous SPI polling during TX costs about 2–2.5 points of reception. Five polls cost nothing measurable.
- **The P=20 timer-wrap stall** (section 8).

### 2.3 f35cal 4, the calibration harness of 17 Dec (built on V13; r2, r3 and r6 were used on the bench)

**Additions over f35cal 3:**
- **Per-slot sweep:** first-check times W + k·V, k = 0…U−1, cycling every slot. A whole curve comes from one run, with drift spread evenly over all W values.
- **Per-class statistics:** first packets (RF_CH written) and second packets are recorded separately. Lateness, SEND duration, poll and listen durations are all histogrammed.
- **Launch timestamps (r5/r6):** the time of the payload-write end (the trigger) and of the pre-trigger point, per packet class.
- **Controlled code-path variants:**
  - C=1 rewrites the unchanged RF_CH on every packet.
  - K=1 starts slots from TX standby.
  - O selects the hop order.
  - L probes RX_DR at offsets inside the window.
  - T sets a stock-like period.
- **Raw per-slot stream:** 18 fields per slot, formatted outside the timed paths, for correlation with timer phase and scheduler events.
- **Environment readout (r6):** MCU die temperature and supply (VREFINT), read between runs. It describes the MCU, not the radio.
- **Bridge validity checks:** explicit per-run checks. Since host revision r8, a run with no TX_DS at all is invalid and stops the request.
- **Bind and initialisation:** the HOPDIAG bind and initialisation procedure (USB bind, operator power cycle, gated module throttle step, reply check on the identity's row) runs when the aircraft is not answering.
- **Dec 14 console support:** the bridge also drives the unmodified Dec 14 console, which made the A–B–A test possible.

**Limits that remain:**
- Everything is MCU-observed.
- The instrumentation itself lengthens the SEND path. This is quantified in section 6.

## 3. Builds and provenance

| Build | Source | Binary SHA-256 | Role |
|---|---|---|---|
| f35cal 3, Dec 14 calibration console, current XN297 driver | `36d77b8` (= public V11 `53c42b2f` + `source/f35cal3_dec14_tree_on_V11_53c42b2f.diff`) | `733174ff27b1721065ba094ad9960d80baa4add288fb86cc2a4b13ff80e50548` | All Dec 14 E-series runs; block B on Dec 17 |
| f35cal 4 r2 | `026e006b` | `67f8a1c3990ab7a812bc52dff971145c55edc7c7de69e01c1e0326353bd38287` | First bind check (00-P0) |
| f35cal 4 r3 | `1b87c363` | `c136ca3b004379b320a7e17f6008f8dc9248e6fafb7632fe7b1f826bb3a77592` | S1, S1b, S3, D1, D2 |
| f35cal 4 r6 | `e94493f6` | `22939fe295479c56e408830fddebfbff27c0e13f6dea105bccf0d3811c24d64e` | D3, A1, A2, link checks |
| Production V13 (reference only, not run in this campaign) | Fork branch `sayzon-f35-v13-experimental` (`0030585a`). Its `Multiprotocol/` tree equals `66279e95` (formerly `6a9cb5a7`) | `3276faf48a9f87918a648f5951cc55c4db91ed282872b92d1c497f0f5565ab34` (`F35_V13_AETR.bin`) | Disassembly and emulation only |
| V11, the PR #1231 upstream candidate (reference only) | `53c42b2f` (formerly `7c1116f9`), released hash reproduced | `c47958a66827f7354a88a8c58f958809302f42d0460d2cdb738d9bc67eafa14d` (`F35_V11_AETR.bin`) | Disassembly and emulation only |

**Where the sources are:**
- **f35cal 4:** the commits are local to the calibration branch `sayzon-f35-v13-cal4` (not pushed). All eleven commits are in `source/f35cal4_patches_on_V13/` (`git am` on `0030585a`).
- **Readable sources:** the three SEND paths and the r6 console header are in `source/readable/`.
- **Main loop:** `Multiprotocol.ino` is identical in production V13 and in the Dec 14 build. r6 adds scheduler counters outside the timed paths (`source/readable/Multiprotocol_ino_V13_to_r6.diff`).

**Firmware files:**
- Every binary used is in `firmware/`, with its ELF.
- Each ELF's `.text`, `.data` and `.rodata` sections were checked byte for byte against the corresponding `.bin`. This includes the V11 ELF against the released V11 binary.
- r4 and r5 were built but never flashed, so they are not included.

## 4. Bench conditions

- **Hardware:**
  - IRX4 Plus module.
  - Q X7 running EdgeTX.
  - Windows PC; USB CDC console on COM4.
- **Aircraft:**
  - Motor physically disconnected.
  - Bound identity 2F 00 6A on Dec 17 (row 3, selector 1).
  - Dec 14 used the radio RX number of that day.
- **Request flow:** every Dec 17 request went through the bridge. Requests were written by the analysis side and copied into the bridge queue. Nothing was flashed automatically: the operator flashed every build.
- **Reply channels:**
  - The aircraft answers on one hop channel at a time, and that channel changed during the evening: 36 in S1 and S3, 52 throughout D2, and 36, 52 or 68 in later requests.
  - **[Measured]** In D2 the total all-position reply rate and the busiest-pair rate move together. The busiest-channel statistic does not hide losses on other channels.
- **Environment:**
  - **[Measured]** MCU die 43.8–44.7 °C, supply 3.282–3.286 V, during A1 and A2.
  - **Not recorded:** radio battery voltage and ambient temperature.

## 5. Results

### 5.1 Dec 14, f35cal 3 [Measured]

First-check success at W (P95, D600, cold slots, included runs):

| W (µs) | 470–485 | 490 | 495 | 500 | 502 | 505 | 510 | 515 | 520 | 530 |
|---|---|---|---|---|---|---|---|---|---|---|
| Success | 0 / 6,000 | 735 / 2,000 (36.8 %) | 1,039 / 2,000 (52.0 %) | 5,971 / 6,000 (99.52 %) | 20,000 / 20,000 | 106,000 / 106,000 | 4,000 / 4,000 | 4,000 / 4,000 | 68,000 / 68,000 | 4,000 / 4,000 |

- **Other measurements that day:**
  - **Spin detection:** 497–520 µs.
  - **Reception:** unchanged at W505 and W520 relative to the baseline (W125/P95, five polls). Paired differences were +0.8 and +1.1 points, not significant.
  - **Polling cost:** −2.5 points with continuous polling (t −5.6).
- **Source:** `docs_dec14/PHYSICAL_TIMING_FINDINGS.md`, the report of that day, kept unchanged.
- **W520 count:** the report of that day gives 92k W520 slots. The rule-based count here is 68,000, because the completed runs of the cancelled request E13 are excluded (section 10).

### 5.2 17 Dec reproduction with f35cal 4 r3 (S1) [Measured]

- **W520:** 9,000 of 9,000 first checks.
- **Sweep edge:** about 6 µs later than Dec 14. Second packets reached 100 % from W500, first packets from W508–510, which leaves about 10 µs of margin at W520.
- **Instrumentation level:** MIN and STREAM against BASE showed no difference in timeouts, stalls, period extremes or reception.
- **Timer phase:** no correlation between misses and timer phase (8 sectors, observed ≈ expected).

The question this raised was whether the Dec 14 result had failed to reproduce because of the conditions, or because of the firmware. Sections 5.3–5.6 answer it.

### 5.3 The first/second-packet split is the RF_CH write [Measured]

| Experiment | Packet | Launch after SEND entry, p5 / median / p95 (µs) | Completion edge, 50 % / 100 % (W, µs) |
|---|---|---|---|
| D3, C=0 (normal) | first (channel written) | 185 / 187 / 189 | 505 / 509 |
| D3, C=0 | second (no write) | 177 / 179 / 181 | 497 / 501 |
| D3, C=1 (unchanged channel rewritten) | first | 185 / 187 / 189 | 505 / 509 |
| D3, C=1 | second (**redundant** write) | 185 / 187 / 189 | 505 / 509 |
| D1, r3, V13 hop order (jumps +47, −16, −16, −15) | first / second | — | 505 / 508 and 496 / 500 |
| D1, r3, V11 hop order (jumps +31, −16, +32, −47) | first / second | — | 504 / 508 and 496 / 500 |

**What the table shows:**
- **D3:** 4,000 slots per class and condition. D1: 8,000 slots per order.
- **Synthesiser:** a write of the *same* channel costs exactly what a real hop costs, and jump distance or order changes nothing. So the 8 µs is the register write (two SPI bytes plus driver code), not synthesiser settling.
- **[Derived] The two SPI bytes alone** take at least 3.6 µs at the 4.5 MHz SPI clock of the IRX4 build.

### 5.4 Launch to completion [Measured, then Derived]

- **[Measured]** The completion edge minus the launch is 318 µs (50 %) and 322 µs (100 %) for every class and condition in D3.
- **[Derived] Adjusting for the time origins:**
  - The launch is timed from callback entry, but W is timed from the deadline, and SEND entry is about 2 µs late (measured).
  - The deadline-referenced launch-to-detection interval is therefore about 316 µs (50 %) and 320 µs (100 %).
  - The 4–5 µs width between 50 % and 100 % matches the 4 µs p5–p95 spread of the launch.
- **[Untested] What the 316 µs consists of** was not measured:
  - The nRF24L01 TX settling time (130 µs in the datasheet).
  - The packet airtime at 1 Mbps.
  - The STATUS-read latency of the check.

  The total is of the order of those three together, but the split is unknown.
- **[Derived] Consistency with the reply timing:**
  - The aircraft's reply starts about 482 µs after the control frame starts (stock transmitter capture, median, n = 3,816).
  - In D2, enabling RX at 650 µs received everything and at 700 µs almost nothing.
  - These two observations place the start of the over-the-air control frame roughly 300–350 µs after the deadline. That fits a launch at about 189 µs plus about 130 µs of TX settling.
  - This is a plausibility check, not a measurement of over-the-air time.

### 5.5 A–B–A: Dec 14 binary versus the current calibration firmware [Measured]

**Run conditions:**
- Identity 2F 00 6A.
- SGF22 table order, the order native to the Dec 14 build (O=1 in f35cal 4).
- Each W run twice, 1,000 slots each, in randomised order.
- All 42 runs valid; 0 timeouts.

| W (µs) | 490 | 495 | 500 | 502 | 505 | 510 | 520 |
|---|---|---|---|---|---|---|---|
| A1, r6 | 0.000 | 0.038 | 0.497 | 0.503 | 0.845 | 1.000 | 1.000 |
| B, Dec 14 binary | 0.332 | 0.502 | 0.997 | 1.000 | 1.000 | 1.000 | 1.000 |
| A2, r6 | 0.000 | 0.036 | 0.497 | 0.502 | 0.849 | 1.000 | 1.000 |
| Dec 14 (from 5.1) | 0.368 | 0.520 | 0.995 | 1.000 | 1.000 | 1.000 | 1.000 |

**Reconstructing per-class rates [Derived]:** the two classes have equal counts, and one class is at 0 or 1 wherever the other is moving. So the pooled rate p gives each class's rate.

| Block | Second packets | First packets |
|---|---|---|
| A (r6) | 0 % at 490, 7–8 % at 495, 99 % at 500 | 0 % up to 502, 69–70 % at 505, 100 % at 510 |
| B (Dec 14 binary) | 66 % at 490, 100 % at 495 | 0 % at 495, 99.4 % at 500, 100 % at 502 |

**[Measured] Shift, r6 later than B:**
- **Pooled 50 % point:** 5 µs (B 495, A 500). This is the "5–6 µs" quoted during the bench session; it mixes the two classes.
- **Second packets:** the 50 % point moves from below 490 to 496, at least 6.5 and probably about 7–8 µs. The 100 % point moves from 495 or earlier to 501, at least 6 µs.
- **First packets:** the 100 % point moves from about 500–502 to 509, about 7–9 µs. The 50 % point is bounded between 4.5 and 9.5 µs by the 5 µs grid of the B runs.

**[Measured] The Dec 14 binary reproduces its own Dec 14 curve** within 0.2–3.6 points per W (largest at W490). **So the Dec 14 result failed to reproduce with f35cal 4 because of the firmware, not the conditions.** Nothing here attributes the shift to temperature, voltage or radio startup, and the stable MCU supply and temperature across A1/A2 give no reason to.

### 5.6 Compiled-code comparison of the SEND path [Measured counts, Derived times]

**Tool:** `analysis/tools/send_path_emu.py` executes the real `SGF22_callback()` of each ELF in a Cortex-M3 emulator (unicorn):
- State is set to FLIGHT_SEND with a measurement run active.
- SPI and the timers are stubbed as always ready.
- The tool counts every executed instruction and SPI byte up to the end of the payload write, and in the first-check callback up to its STATUS read.

**[Measured] Executed counts:**

| Build | First packet: instructions / SPI bytes | Second packet: instructions / SPI bytes | First check: instructions before the STATUS read |
|---|---|---|---|
| V11 (PR #1231) | 3,352 / 24 | 3,272 / 22 | 45 |
| Production V13 | 3,352 / 24 | 3,272 / 22 | 45 |
| Dec 14 f35cal 3 | 3,506 / 24 | 3,426 / 22 | 119 |
| r6 f35cal 4 | 3,650 / 24 | 3,542 / 22 | 121 |

**[Measured] Where the extra instructions are (first / second packet):**
- **Callback body:** the inlined SGF22/F35 callback body runs 84 / 80 instructions in production, 160 / 156 in Dec 14 and 259 / 244 in r6.
- **r6 bookkeeping before the launch:** safety check 30, lateness 28, counter adds 21, `F35C_full()` 18 / 9, histogram increment 8 / 0.
- **In both calibration builds:** `micros()` 17 and a USB status check 9.
- **Payload write:** production's copy of `XN297_WriteEnhancedPayload` is a different compiler clone and runs 8 instructions more (275 against 267).
- **SPI:** every build writes the same 24 / 22 SPI bytes before the launch.

**[Derived] Time model:**
- **Form:** time = a × instructions + s × SPI bytes.
- **Fit:** fitted to r6's measured launch medians (187 and 179 µs), giving a = 0.0387 µs per instruction (2.8 cycles at 72 MHz) and s = 1.91 µs per SPI byte. The SPI value is plausible: 8 bits at 4.5 MHz is 1.78 µs, plus the RXNE loop.
- **[Measured, independent check]** The model predicts the C=1 second packet at 187.0 µs against a measured median of 187 µs.
- **Sensitivity:**
  - The medians come from 1 µs bins. With ±0.5 µs on each, s ranges 1.15–2.68.
  - Constraining s to 1.78–2.20 µs (physical SPI time) gives a = 0.0369–0.0395 µs per instruction.

**[Derived] Predicted completion shift** (launch difference minus check difference):

| Comparison | First packets | Second packets |
|---|---|---|
| r6 − Dec 14 | 5.2–5.6 µs | 4.2–4.5 µs |
| r6 − production V13 | 8.2–8.8 µs | 7.2–7.7 µs |

**[Measured] Lateness:**
- **r6 against the Dec 14 binary:** both SEND entry and check entry are about 1 µs later in r6 (2.0 against about 1.0 µs). The two effects cancel in the comparison.
- **Production:** lateness was not measured.

**Conclusion [Derived]:**
- **Instructions explain most of the shift.** The extra instructions before the payload write explain 4.2–5.6 µs of the measured 6.5–9 µs r6-versus-Dec-14 shift, about two thirds.
- **[Untested] About 2–3 µs is unexplained.** Possible causes, none of them tested:
  - The constant cycles-per-instruction assumption does not hold across builds, for example through flash wait states and prefetch effects of different code placement.
  - Something outside the paths emulated here.
- **The answer to the question asked:** yes, the additional instructions before payload transmission are the main cause. They do not account for the whole shift.

### 5.7 Production V13 timing [Derived, untested on hardware]

- **Prediction:** production completes 7.2–8.8 µs earlier than r6 in W terms, before production's lateness, which is not measured but is presumably about 1 µs like the Dec 14 build. That places its first-packet 100 % point at about W500–502, the same as the Dec 14 binary's measured 500–502.
- **If the unexplained 2–3 µs is specific to r6:** production would be earlier still.
- **Margin:** in either case production's W520 margin is about 18–20 µs, against about 11 µs measured on r6.
- **How to measure it:** a cycle-accurate measurement on production requires either a logic analyser on CSN and IRQ, or a build that differs from production only by one timer read after the payload write. Neither was done.

### 5.8 Receive window [Measured]

D2 (r3, first check and RX enable at W = D, 4 × 1,500 slots, all replies on channel 52):

| First check / RX enable | Busiest-pair reply rate | All-position replies per slot | Paired vs W520 |
|---|---|---|---|
| 520 | 0.847 | 0.212 | — |
| 600 | 0.850 | 0.212 | +0.25 points (t 0.44) |
| 650 | 0.862 | 0.215 | +1.5 points (t 0.80) |
| 700 | 0.067 | 0.017 | −78 points (t −57) |
| 750 | 0.000 | 0.000 | −85 points |

S3 (r3, channel 36, 6 paired rounds of 1,500 slots):
- **RX_DR probe:** RX_DR is first visible in the 930–940 µs bin after SEND entry, and in every probe from 950 µs on.
- **R450:** −2.7 points against R700 (t −2.24).
- **Probe cost:** one extra STATUS read during the window (PR520) costs −1.6 points (t −1.66, not significant).

### 5.9 Standby start (K=1) [Measured, this configuration only]

**Condition:** at the end of each window the radio was left powered in PTX standby, with an empty FIFO and CE active, instead of being powered down.

**Runs** (W300–510 sweep, step 10):
- D3 attempt 1, unbound at the time.
- D3 attempt 2, which began with K=1 right after a passing link check.
- D3-c-standby-only, which also came right after a passing link check (250 of 250 acknowledged).

**Result:**
- Every K=1 run had 0 acknowledged packets from its first slot.
- A smoke check right after D3-c-standby-only, at the defaults, was also at 0.
- The aircraft beeped (lost-link alarm).
- **Operator observation, not measured:** about one minute later the aircraft reconnected without a rebind.
- **[Measured]** The bridge's link check before A1-c (01:48:48 UTC) still saw 0 of 250 acknowledged. It ran the HOPDIAG procedure (bind, power cycle, module throttle step, reply check), and afterwards 250 of 250 were acknowledged.

**What this does and does not show:**
- **Shown:** in this firmware (r6), on this module and aircraft, a K=1 run stopped the aircraft from acknowledging, and the effect outlasted the run.
- **Not shown:**
  - Whether the radio, the emulation layer or the aircraft causes it.
  - Whether a different standby implementation would behave the same, for example CE low, which this board cannot do.
  - Whether standby start changes the completion time.
- **Scope:** nothing here generalises beyond this configuration.
- **First-slot puzzle:** the first slot of a K=1 run follows a normal power-down and is cold. That slot failed as well, which is not explained.

## 6. Instrumentation overhead and production V13: what remains uncertain

| Quantity | Status | Value |
|---|---|---|
| Launch time in r6 | Measured | 187 / 179 µs after entry (first / second) |
| r3 → r6 instrumentation change | Measured | Edges within 1 µs (D1 r3 against D3 r6) |
| Launch time in Dec 14 and production | Derived | Dec 14: 181.4 / 174.5 µs. Production: 175.5 / 168.6 µs |
| Shift from the extra instructions, r6 − Dec 14 | Derived | 4.2–5.6 µs |
| Shift measured, r6 − Dec 14 | Measured | Pooled 50 %: 5 µs. Per class: about 6.5–9 µs |
| Unexplained part | Untested | About 2–3 µs |
| Production edge and margin | Derived and untested | First-packet 100 % at about W500–502; margin about 18–20 µs at W520 |

**PR #1231:** the upstream-candidate build (V11) executes exactly the same instruction and SPI counts as V13 on both paths, so everything said here about production V13 applies to it as well.

**Effect on the decision:** none. W520 is supported by the slowest build (r6: about 11 µs margin, 0 of 4,000 missed, and r3: 0 of 60,000 missed). Every faster build has more margin.

## 7. Statistical justification of the constants

| Constant | Evidence | Decision |
|---|---|---|
| **W520** (first TX_DS check) | **Zero-failure record:** 0 misses in 134,000 fixed-W520 cold slots (f35cal 3 on 14 Dec: 68,000; f35cal 4 r3: 60,000; r6: 4,000; Dec 14 binary on 17 Dec: 2,000). Slowest builds alone (r3 + r6): 64,000, so 32,000 per class, 95 % upper bound 9.4 × 10⁻⁵ per class. **Margin:** to the 100 % point of the slowest class, 11 µs (r6) and 18–20 µs (Dec 14 build, production derived). **Reception:** equal to the baseline at W520 (Dec 14: +1.1 and −0.6 points, 10 and 8 pairs). **Polling:** the single check removes 4 of 5 completion polls | Retain |
| **P95** (poll after a missed first check) | **Never exercised:** no W520 first check missed, so P95 never ran in these data. If it does, the next poll at 615 µs is clamped to D600. **Timer-wrap distance:** P95 is far from the P≤20 region where the stall occurred. **Reception:** P50 (8 reads) cost −2.4 points (not significant, 3 pairs) and continuous polling −2.5 points (t −5.6). A short P gains nothing | Retain |
| **D600** (TX deadline and RX-enable fallback) | **Timeouts:** none at P95/D600 on either day (0 of 134,000 at W520). **Completion margin:** about 90 µs past the slowest 100 % point (509). **Receive margin:** RX enable at 600 and 650 is lossless; 700 loses 78 points. D600 is 50–100 µs inside the cliff | Retain |
| **R700** (RX window) | **Reply detection:** RX_DR visible from 930–950 µs after entry; the R700 window closes about 1,220 µs after the deadline, about 270 µs after the latest reply seen. **Shorter window:** R450 lost 2.7 points (t −2.2). **Period:** D600 + R700 + guard fits the shortest stock period (3,968 µs) | Retain |

**Statistical notes:**
- The upper bound is the exact one-sided binomial bound, 1 − 0.05^(1/n).
- All bounds assume independent slots. The timer-phase and run-length checks of S1 found no correlation (section 5.2).

## 8. The timer-wrap scheduler problem (Dec 14)

**[Measured]** The observation, from E03 run 33 with P=20:
- 243 SEND periods were stretched by 32,772 µs. A full 16-bit TIMER2 wrap is 32,768 µs.
- Detection was as late as 33,281 µs.
- The run took 23.7 s instead of 15.9 s.
- Replies spread over all four hop channels.

**[Untested] Proposed mechanism:** in the upstream main loop, when `OCR1A += next_callback` leaves the deadline equal to the current timer count (`diff == 0`), the code treats it as not yet due and waits for a compare event that only comes after a full wrap.
- It is reachable when a callback returns about its own execution time. At P=20 the instrumented poll callback took about 20–23 µs.
- It was not deliberately reproduced.
- A candidate guard is to treat `diff` ≤ 1 tick as due.

**[Measured] Exposure:**
- No stall in more than 100,000 P95 slots on 14 Dec.
- No stall in any f35cal 4 run. r3/r6 count waits over 30 ms with `micros()`, and the count was 0 everywhere.

**[Derived] Production V13:** W520 puts the first-check deadline about 330 µs after the end of SEND, far from `diff == 0`.

**Full record:** `docs_dec14/SCHEDULER_TIMER_WRAP_INVESTIGATION.md`. It is a separate upstream topic and was not raised in PR #1231.

## 9. Findings for other MultiProtocol implementations

The F35 work suggests the following for protocols that use the XN297 emulation on the nRF24L01 with CE held active, as on the IRX4 Plus and similar STM32 boards:

1. **Every SPI register write placed before the payload write delays the launch** by its SPI time plus driver code: about 8 µs for an RF_CH write on this build.
   - **[Measured here]** A redundant channel write costs exactly as much as a real one. Skipping writes of an unchanged channel is free time.
   - **Limitation:** measured on one STM32 build at 4.5 MHz SPI. Other boards and AVR builds have different SPI clocks and code costs.
2. **A fixed post-payload wait calibrated on instrumented firmware is conservative** by the instrumentation's own launch delay: about 4–9 µs here.
   - **Limitation:** the size depends entirely on the instrumentation. Calibrating with Pascal's counted-loop method on the production code path avoids it.
3. **Calibrate per packet class.** Wherever some packets carry an extra register write (hops every second packet here), the completion curve is two-stepped, and a pooled 50 % point hides the later class.
4. **A single check after the completion edge costs nothing in reception; continuous polling during TX does** (about 2.5 points here).
   - **Limitation:** the reception cost was measured on one aircraft receiver. Its mechanism (SPI activity during TX) was not isolated.
5. **Return delays far from the callback's own execution time.** The `diff == 0` hypothesis (section 8) applies to any protocol whose callback returns about its own duration. It is untested.
6. **The standby-start result (5.9) is not a general finding.** It is listed so that nobody reuses that configuration without testing it.

All of these are bench observations with one module, one radio and one aircraft type. None was checked on other protocols' receivers.

## 10. Invalid and excluded runs

**Totals:**
- **17 Dec:** 199 run records, 71 excluded.
- **14 Dec:** 232 run records, 46 excluded.

The per-run list is in `analysis/output/excluded_runs.csv`, and the full per-run tables are `runs_dec17.csv` and `runs_dec14.csv`. Rules:

| Rule | Meaning | Runs |
|---|---|---|
| X1 | Bridge-invalid or scheduler anomaly | 14 Dec: E03 run 33 (P=20, timer-wrap stalls) |
| X2 | No TX_DS in the whole run: the aircraft was not acknowledging. The run holds no completion information | 17 Dec: A1-current (14; r6 just flashed, aircraft not bound and not initialised); D3-launch-trigger (12; same cause, first condition K=1); 5- and 6-smoke-r6 (2); A1-current-b (11 completed runs, cancelled by STOP when the aircraft beeped); D3-launch-trigger-b (12; first condition K=1); D3-c-standby-only (1); smoke-after-standby (1) |
| X3 | Cancelled or terminated request | 14 Dec: E04 last run (D = W = 490: 1,000 of 1,000 timeouts, stopped by the bridge's timeout-rate check); E11 (parameter rejected, no runs); E13 (5 completed runs) and E14 (1), cancelled with the STOP file; S01 and S02 (intentional safety tests) |
| X4 | Link check rather than calibration | 17 Dec: 00-P0 (4), 00b/00c/00d smoke (12), 7-smoke-r6c (1); 00-P0-bind-own_194914 (failed bind, no runs) |
| X5 | Legacy XN297 driver (`cac6286`), kept for the record | 14 Dec: L01, L02, L03 (32) |
| X6 | Manual interactive runs before the bridge | 14 Dec: 3 |

**[Measured] Validity bug:** the bridge before host revision r8 marked X2 runs as valid, because a run with no TX_DS passed every other check. Host r8 makes such a run invalid and stops the request. This report applies the rule retroactively.

## 11. Corrections to statements made during the bench session

- **Per-class zero-failure count:** "38,000 W520 slots per packet class" was wrong. The rule-based count for the f35cal 4 builds is 64,000 pooled (32,000 per class), and 134,000 pooled across all builds.
- **Size of the shift:** "5–6 µs" is the pooled 50 % shift. Per class the shift is about 6.5–9 µs (section 5.5).
- **The first zero-acknowledgement runs on r6** were first described as the radio not transmitting. They were in fact runs with an aircraft that was not bound and initialised.
- **Dec 14 W520 count:** the Dec 14 report's 92k W520 slots includes the cancelled request E13. Under this report's rules the count is 68,000.

## 12. Reproducing the numbers

```
pip install unicorn pyelftools cxxfilt        # cxxfilt only demangles names in the attribution table
cd analysis
python3 build_tables.py                       # per-run tables and exclusions
python3 calibration_summary.py                # every measured number in sections 1 and 5 to 7
python3 send_path_model.py                    # section 5.6 (about 5 minutes)
```

**Outputs:** `analysis/output/`. The run outputs are committed, so they can be compared.

**Firmware rebuild:**
1. Fetch the exact commits from `source/f35cal4_commits.bundle`, on top of fork commit `0030585a`. The bundle keeps the original commit IDs; the patch files are the same commits, in readable form.
2. Check out `e94493f6` for r6.
3. Run `analysis/tools/mkcal4.sh` with the multi4in1 STM32F1 1.3.1 core and xpack arm-none-eabi-gcc 8.3.1.

**[Measured]** A rebuild of r6 this way differs from the bench binary in exactly 4 bytes: the `@BUILD` time string, which comes from the compiler's `__TIME__`. Everything else is identical. The Dec 14 build's source tree is the public V11 commit `53c42b2f` plus `source/f35cal3_dec14_tree_on_V11_53c42b2f.diff`, which changes three files under `Multiprotocol/`. Applying it reproduces the `36d77b8` tree exactly. The original three commits, based on a non-public working-history commit, are in `source/f35cal3_dec14_patches/` for reference.

**PC host harness:** `analysis/tools/cal4_host.cpp` compiles the real `.ino` against stubs:
- `selftest`: 70 checks.
- `trace`: SEND/WAIT/LISTEN schedule equivalence against an uninstrumented V13 build.
- `device`: a pseudo-terminal simulator for the bridge.
