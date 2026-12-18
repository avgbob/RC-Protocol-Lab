# Engineering Verdict — Stock SAYZON F35 Timing Completeness

**Central Question:** Our receiver-derived V13 traversal matches both captured stock transmitters (TX1 `08 00 92`, TX2 `08 00 B1`), yet diagnostic experiments show slower recovery than V11 under channel-selective loss. Is this an intrinsic property of the factory protocol, or have we overlooked a timing, phase, sequence, adaptation, or synchronization mechanism in the stock transmitter?

---

## 1. Explicit Verdict Across the 5 Candidate Outcomes

| # | Candidate Outcome | Supported? | Epistemic Tag | Basis |
|---|---|---|---|---|
| **1** | **Stock and V13 have essentially the same transmission schedule and predicted recovery behavior.** | **YES — PRIMARY CONCLUSION** | `[Measured]` + `[Simulated]` | Both stock TX1/TX2 and physical V13 transmit 2 packets/channel with shorter intra-dwell than inter-channel spacing (+20 µs stock vs. +16 µs MPM physical from 8 µs `RF_CH` SPI write) and a ~31.8 ms tour (+63–74 µs slower in stock, +2,000 ppm). Replaying exact stock schedules produces recovery latencies within **±0.2–0.6 ms** of V13 uniform across all 7 simulated regimes. |
| **2** | **The correct factory traversal genuinely has a recovery disadvantage under certain conditions.** | **YES — CO-PRIMARY CONCLUSION** | `[Derived]` + `[Simulated]` | Because the F-35 receiver parks on one anchor channel and steps slowly (T_loss ≈ 40–44 ms, T_dwell ≈ 40–42 ms > T_tour ≈ 31.8 ms), co-rotating with the receiver scan order (factory / V13) causes channel 1's first post-outage dwell (35.8 / 39.8 ms after `pkt2`) to arrive just *before* T_loss, adding ~12.6–13.3 ms (~0.4 tour) on channel-selective / anchor-only loss relative to non-factory V11 orders—while matching or beating V11 on broadband blackouts (P95 35.6 vs. 39.5 ms). Factory fidelity and minimum single-channel-loss latency are **not synonymous**. |
| **3** | **A stock-specific timing detail compensates for the disadvantage.** | **NO — REFUTED** | `[Measured]` + `[Simulated]` | Neither the +63–74 µs/tour slower stock clock, nor the +20 µs hop asymmetry, nor the newly discovered +11 µs response-dependent `pkt2` shift eliminates or reverses the disadvantage across 40–44 ms receiver timing. The nonlinear comb-edge cliff where +63 µs/tour helps is only **79 µs wide** (39.70–39.78 ms), below the empirical timeout band and 10x narrower than RX oscillator tolerance. |
| **4** | **Another synchronization mechanism is missing from our implementation.** | **NO EVIDENCE OF ANY MISSING MECHANISM** | `[Measured]` + `[Derived]` | Across 100,342 TX1 flight packets, 9,074 bind packets, and 29,547 TX2 packets: **0** retransmissions/3-packet dwells, **0** sequence/PID resets, **0** tour-period changes on reply loss, **0** post-bind `A0`/`A1` packets. On the receiver side, valid HOPDIAG 3.4.1 E2b falsifies sequence/PID-derived hop phase (p = 1.0) and E2a confirms elapsed-silence scanning (p = 0.0005). |
| **5** | **Existing data cannot distinguish these explanations.** | **PARTIAL CAVEAT ONLY FOR UNMEASURED STOCK-TX LIVE RECOVERY** | `[Measured — Scope Limit]` | Single-channel stock captures cannot directly observe simultaneous 4-channel order changes during live aircraft loss, and no stock transmitter has been bench-tested against the aircraft under controlled retain-one suppression. However, the independent fixed-channel timing evidence + E1/E2 receiver constraints already resolve Outcomes 1–4 to high engineering confidence. |

---

## 2. Classification of Every Key Conclusion by Epistemic Status

- **`[Measured]`:**
  - Stock TX1 quiet schedule: `intra = 3,968.0 µs` (n = 37,696), `t7 = 27,855.0 µs` (n = 32,523), full tour = **31,823.0 µs** (35-hour drift 31,815–31,827 µs); bind `A0 = 15,911.0 µs` (n = 9,022) = exact half-tour.
  - Stock TX2 quiet schedule: `intra = 3,969.0 µs` (n = 13,635), `t7 = 27,865.0 µs` (n = 11,596), full tour = **31,834.0 µs**.
  - Stock TX1 response-dependent `pkt2` shift: **+11.0 µs** (3,968 -> 3,979 µs) during active CH24 replies, with exact compensating -11.0 µs on `t7` and **0 µs** tour-period change; vanishes immediately on silence.
  - Zero TX adaptation anomalies across 100,342 TX1 and 29,547 TX2 flight packets (0 extra dwell packets, 0 sequence/PID resets, 0 skipped channels, 0 post-bind `A0`/`A1`).
  - Valid HOPDIAG 3.4.1 E1/E2 (30 valid trials, 0 TX timeouts): receiver steps strictly on elapsed silence (E2a Holm p = 0.0005), independent of TX sequence/PID (E2b Holm p = 1.0).
  - MultiProtocol V11/V13 physical on-air asymmetry (`792be49b` D3): 3,962 µs intra-dwell / 3,978 µs inter-channel, 31,760 µs tour.
- **`[Derived]`:**
  - Stock inter-channel intervals: 3,987.75 µs (TX1) and 3,989.50 µs (TX2), i.e. +20 µs hop overhead.
  - Single-tour offset at t ≈ 40 ms between stock and V13 is 79 µs (comb-edge cliff width = 0.20% of T_loss); rejection of the 64 µs tour difference holds under the nonlinear cliff model.
- **`[Simulated]`:**
  - Stock TX1, Stock TX2, V13 uniform, V13 physical on-air, and V13 stock-like all yield ~64.6–65.4 ms mean anchor-loss recovery and ~108.5–110.5 ms retain-one recovery across T_loss in [40, 44] ms, T_dwell in [40, 42] ms—within ±0.2–0.6 ms of each other and ~8–13 ms slower than non-factory V11 orders, while matching/beating V11 on broadband blackouts (17.4–18.1 ms mean, 35.6 ms P95 vs. 39.5 ms).
- **`[Speculative]`:**
  - Dynamic reordering of the 3 unobserved channels during silence (unobservable on a single-channel sniffer, though contradicted by static AUTO dumps).

---

## 3. Practical Recommendation: Is Another Hardware Experiment Necessary?

**No additional hardware experiment is required to validate V13's timing completeness.**
- V13 already reproduces the complete functional stock SAYZON F35 protocol: frequency set, hop-row arithmetic, mod-4 traversal order, 2-packet dwell, ~31.8 ms tour, 15.91 ms bind period, and Enhanced-ShockBurst ACK/telemetry timing.
- Changing `SGF22_F35_DATA_PERIOD` from 3,970 µs to 3,968/3,988 µs (+64 µs/tour) is **optional and cosmetic**: it has no meaningful RF or recovery benefit (±0.2–0.6 ms simulated; null in HOPDIAG Experiment D).
- The ~8–13 ms channel-selective recovery difference is an **intrinsic geometric property of the factory protocol** when T_dwell > T_tour, NOT a bug or omission in V13, and is negligible for RC flight (0.4 of a 31.8 ms tour, with equal/better P95 on broadband blackouts).
- **Only if** someone specifically wished to close the single remaining unmeasured empirical gap (multi-channel stock-TX behavior during live aircraft RF loss), the smallest possible check would be a ~5-minute passive dual-sniffer or SDR waterfall capture of stock TX1 bound to the aircraft while briefly shielding the aircraft—**no firmware changes or new HOPDIAG bench campaign are justified.**
