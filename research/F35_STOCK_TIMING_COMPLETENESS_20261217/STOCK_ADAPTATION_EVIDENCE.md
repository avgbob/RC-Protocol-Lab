# Stock Transmitter Adaptive-Behavior Evidence Audit

**Question:** Does the stock SAYZON F35 transmitter change its transmission schedule, order, dwell, sequence, or acquisition behavior when the aircraft stops responding?
**Generator:** `scripts/analyze_stock_timing.py` across all 31 TX1 (`08 00 92`) files in `1196_33471553` (100,342 flight packets, 9,074 bind packets, 191 captured ACK/telemetry packets) and TX2 (`08 00 B1`) Dec 16 AUTO (29,547 flight packets).

---

## 1. Smoking-Gun Finding: Response-Dependent +11 µs `pkt2` Delay (No Tour-Period or Schedule Adaptation) `[Measured]`

Across three independent TX1 captures on CH24 (`Pasted text(20261002-032825).txt`, `20261002-144955.txt`, and `20261002-152421.txt`), the aircraft alternates between **not replying on CH24** (either off or anchored on another channel) and **actively replying on CH24** (evidenced by captured `P(0)=` empty ACKs and `P(1)=D0/E0/F0` status replies arriving ~485–500 µs after missed TX packets).

In `Pasted text(20261002-152421).txt` (8,695 lines), the correlation is exact across five consecutive regime transitions `[Measured]`:

| Line Window | Captured ACKs (`P(0)`/`P(1)`) | Median `pkt1 -> pkt2` (`intra`) | Median `pkt2 -> next pkt1` (`t7`) | Full Tour (`intra + t7`) | Regime |
|---|---:|---:|---:|---:|---|
| L1–L250 | 0 | **3,968.0 µs** | **27,852.0 µs** | **31,820.0 µs** | Quiet (no CH24 replies) |
| L251–L1750 | 8 (L370–L1607) | **3,977–3,980 µs** | **27,840–27,845 µs** | **31,820–31,821 µs** | **ACK-active (+11 µs pkt2 shift)** |
| L1751–L5000 | 0 | **3,965–3,969 µs** | **27,851–27,856 µs** | **31,821–31,823 µs** | Quiet (no CH24 replies) |
| L5001–L6750 | 54 (L5056–L6669) | **3,978–3,980 µs** | **27,843–27,848 µs** | **31,822–31,823 µs** | **ACK-active (+11 µs pkt2 shift)** |
| L6751–L8695 | 0 | **3,967–3,968 µs** | **27,854–27,857 µs** | **31,822–31,824 µs** | Quiet (no CH24 replies) |

**Exact mechanism verified on L5056–L5057 of `152421` `[Measured]`:**
- At L5056, XN297Dump missed `pkt1` and captured the aircraft's `P(1)=E0` reply at `dt = 32,315 µs = 31,822 + 493 µs`.
- At L5057, `pkt2` arrived `3,491 µs` after `P(1)=E0`, giving `pkt1 -> pkt2 = 493 + 3,491 = 3,984 µs`.
- Even when XN297Dump captured `pkt1` and missed the reply (L4997–L5053), `pkt1 -> pkt2` remained at ~3,979–3,980 µs and `t7` shrank by -11.5 µs, keeping the master tour period locked at **31,822.0 µs**.
- **Interpretation `[Derived]`:** When the stock TX receives an ACK/telemetry packet after `pkt1`, its MCU takes ~11 µs extra to read/process the RX payload (or exits RX mode on `RX_DR` ~11 µs later than the timeout path), delaying `pkt2` by +11 µs, while its hardware frame timer keeps the next tour's `pkt1` locked to 31,822 µs. **Crucially, this shift disappears the moment the aircraft stops replying—meaning it is strictly absent during RF loss/recovery and cannot aid reacquisition.**

---

## 2. Systematic Search for All 8 Adaptive Behaviors

| Candidate Adaptation | Evidence Found | Quantitative Observation Power | Classification: Evidence of Absence vs. Absence of Evidence |
|---|---|---|---|
| **1. Retransmissions / increased dwell duration (>2 pkts/ch)** | **0 / 100,342** TX1 flight packets; **0 / 29,547** TX2 packets (`true_dwell_3plus = 0`) `[Measured]` | Directly observable on fixed-channel sniffer in both aircraft-on (ACK-active -> quiet transitions) and aircraft-off captures | **Strong evidence that adaptation does NOT occur** during normal flight or loss of replies on CH24. |
| **2. Sequence or Enhanced PID resets** | **0 / 100,342** TX1 packets; **0 / 29,547** TX2 packets (`true_seq_anomalies = 0`, `true_pid_anomalies = 0`) `[Measured]` | Every consecutive intra-dwell pair increments `pay[0]` by +1 and `pid` by +1 mod 4; across 51 apparent short-dt anomalies, 30 followed an ACK and 21 followed non-P(9) lines (0 true P(9)->P(9) skips) | **Strong evidence that sequence/PID resets do NOT occur** when replies stop. |
| **3. Tour-period change / phase correction on reply loss** | **0 µs tour shift** across 5 quiet<->ACK-active transitions (31,822.0 µs vs. 31,823.0 µs) `[Measured]` | Sub-2 µs sensitivity across 43,000+ TX1 pairs and 13,635 TX2 pairs | **Strong evidence that master tour period and phase do NOT adapt** when replies cease. |
| **4. Response-dependent slot scheduling** | **+11.0 µs `pkt2` delay** ONLY while replies arrive (3,968 -> 3,979 µs), immediately reverting to 3,968 µs when replies stop `[Measured]` | Directly resolved at single-tour resolution in `032825`, `144955`, `152421` | **Confirmed micro-effect (RX-processing latency), NOT a recovery mechanism** (vanishes on silence and is 1,000x too small to shift comb alignment). |
| **5. Frequency repetition or skipped frequencies** | **0 occurrences** of `t7 < 27.8 ms` (which would indicate a skipped channel) or `t7 > 27.9 ms` (an extra visit to another channel, except integer multiples from missed sniffer packets) `[Measured]` | `t7` SD is 4.81 µs on TX2 (n = 11,596) and tightly unimodal at 27,855 µs on TX1 (n = 32,523) | **Strong evidence that neither skipping nor extra-dwell repetition occurs** during aircraft-off or reply-loss intervals. |
| **6. Traversal order changes** | **Not directly observable** on a single fixed-channel sniffer; AUTO dumps show static factory order `[Measured — Limited]` | Fixed-channel logs prove CH24/CH12 recurs every 8 slots (31.8 ms), which allows permutations of the *other* 3 channels without changing `t7` | **Absence of evidence** for dynamic reordering of the other 3 channels during silence (though AUTO dumps in aircraft-off state show fixed factory order, making dynamic reordering highly unlikely `[Speculative]`). |
| **7. Additional acquisition (`A0`/`A1`) packets during flight** | **0 `A0`/`A1` packets** observed in any flight capture after bind completion, including long aircraft-off captures (`031720`: 9,000 pkts ≈ 143 s; TX2 AUTO: 29,547 pkts ≈ 470 s) `[Measured]` | High power on CH28 (bind channel) during `030108`, `034930`, `035508`, `040544`, `040813`, and on flight channels | **Strong evidence that stock TX does NOT inject `A0`/`A1` re-acquisition packets** on flight channels or revert to bind mode after losing telemetry. |
| **8. Multi-channel simultaneous RF observation during live aircraft loss** | **No capture exists** (all stock captures are single-channel XN297Dump logs) | Cannot simultaneously log all 4 channels + live aircraft servo response | **Absence of evidence** for simultaneous 4-channel stock-TX behavior during live aircraft fades. |
