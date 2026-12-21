# Investigations required by the 15:42 brief (items 2, 6, 10, 11)

**Tags:**
- **[OBS]** data or source;
- **[REP]** executed here;
- **[INF]** inference;
- **[HYP]** unverified.

All analyses are offline. There were no physical experiments and no firmware change.

## Item 2: host receipt time as a coarse reference

**Script and data.** `investigate_host_latency.py` produces `results/host_latency_investigation.json`. It uses every preserved hardware transcript that stamps each received line with host monotonic time (`<utc> <host_s> < @raw <dev_us> …`). All five are **single-receiver** sessions. The repository has no simultaneous two-receiver transcript.

| Session | @raw lines | Span (s) | Host clock: smallest steps | Device vs host rate | 1-s envelope minima around fit (p5/p50/min) | Excess delay over envelope (p50/p90) | Batched lines |
|---|---|---|---|---|---|---|---|
| P050 | 2,160 | 584 | **15,000 / 16,000 µs** | +12.2 ppm | −6.4 / +9.6 / −8.9 ms | 31 / 57 ms | 723 |
| P051 | 5,916 | 1,011 | **15,000 / 16,000 µs** | +10.2 ppm | −6.1 / +8.0 / −11.6 ms | 32 / 63 ms | 2,955 |
| P052 | 10,856 | 607 | **16,000 µs** | −9.0 ppm | −5.5 / +3.7 / −9.2 ms | 34 / 63 ms | 7,291 |
| P51-R1 | 51,734 | 2,754 | 10 µs | −47.0 ppm | −1.8 / 0.0 / −3.1 ms | 35 / 91 ms | 42,159 |
| P51-R2 | 26,583 | 1,642 | 7 µs | −46.8 ppm | −1.8 / −0.1 / −2.8 ms | 34 / 67 ms | 18,873 |

**[REP] What the data show.**

- **OS scheduling and clock resolution.**
  - Three sessions used a host clock that advances in 15.6 ms steps, consistent with a default Windows timer tick [INF].
  - One step there is already wider than half an A0 slot (7.96 ms), so host time cannot exclude a one-slot alias on such a host at all.
- **Buffering.**
  - Lines typically arrive about 31–35 ms above the lower envelope.
  - Thousands of lines arrive in batches: host gap less than a quarter of the device gap.
  - Stalls reach seconds (P51 sessions p99 up to tens of seconds: the old engine's decode stalls).
- **Envelope stability.** Even on µs-resolution hosts, the 1-s window minima scatter about ±2–3 ms around the fitted line.

**Cannot be established from any preserved evidence:**

- **Firmware polling.** Polling enters the device timestamp, not the host time; it is measured below.
- **The constant minimum transport delay of any receiver.** It is unobservable from one device/host clock pair.
- **The differential minimum delay between two receivers.** This is the quantity that decides alias exclusion. It needs a two-receiver session.
- **Correlated delays.** Whether two readers on one host stall together, which would cancel in a difference, is also untested.

**[INF] Conclusion.**
- Host time is reported as a **diagnostic** in the evidence (`dual_alignment.host_coarse_diagnostic`). It is never an input to alignment.
- The diagnostic does not claim a latency bound. It states the differential minimum delay that would have to hold for host time to exclude a whole-slot alias: P/2 − 4e − envelope scatters − host clock steps. When that is negative, it says host time cannot exclude aliases in that capture.
- `clockmap.py`'s 5 ms default is **not** used as a bound anywhere in this candidate (item 1).

## Item 2 (firmware polling) and item 6: sequence context and inter-arrival timing

**Script and data.** `investigate_a0_sequence_context.py` produces `results/a0_sequence_context.json`.

**[REP] A048, single receiver:**
- 917 A0 on a 1,297-slot grid (29.3% unobserved), fitted period 15,919.04 µs.
- Residuals around the grid **wander slowly**: sd 45.6 µs, range −98 … +76 µs, slot-to-slot change rms 3.9 µs, lag-1 autocorrelation 0.98, lag-64 (about 1 s) 0.63.
- **[INF]** No sawtooth wraps appear. That argues against a pure polling-beat artefact, but cannot exclude polling jitter of a few µs.

**Two hypotheses one receiver cannot separate:**
- **H-TX:** the wander is transmitter scheduling, common to both receivers.
- **H-RX:** the wander is receiver-side, independent per receiver.

**Simulation:** 150 trials, 300-slot overlap, shifts ±8.

| White noise per receiver (µs) | 0 | 5 | 10 | 20 | 40 |
|---|---|---|---|---|---|
| H-TX: correct slot shift found | 100% | 90% | 35% | 10% | 5% |
| H-TX: median second-best/best score | n/a | 1.20 | 1.05 | 1.04 | 1.04 |
| H-RX: median second-best/best score (a "best" shift is still returned) | 1.03 | 1.02 | 1.03 | 1.03 | 1.03 |

**[INF] Conclusion.**
- Sequence context could resolve the slot only if the wander is transmitter-side **and** receiver white jitter is ≤ about 5 µs.
- Its score ratio overlaps the H-RX case, so it cannot flag its own failures.
- It is **hypothesis-grade** and is not used for any decision. Interval-based gap matching on loss patterns does not help either: losses are independent per receiver, so they carry no common signature.

**Protocol-specific observations: the method adopted** (`bind_alignment.py`).

- **[OBS]** `SGF22_nrf24l01.ino`: A0 is sent until the aircraft replies, then a finite A1 run, then flight; A0 is not sent after the first A1.
- **[OBS]** A048: A1 continues the A0 slot grid (gaps 15,878–15,925 µs).
- Each receiver brackets the first A1 slot between its last A0 and its first A1, giving a finite **feasible set of slot shifts**. It is unique when neither receiver lost a boundary frame.
- **[REP]** Simulated replays at 29% loss: about a quarter of trials are resolved (`conditional`) and the rest stay `ambiguous`, with **0 wrong accepted intervals** (`synthetic_validation.json`).
- The aircraft's single-shot replies (ACK, 0x51 confirmation) could add constraints. They are **not used**: whether they are ever repeated is not established [HYP].

**Answer to item 6.** The repeated A0 stream alone cannot be aligned: proven ambiguous, and the A048 negative control still holds. The bind **transition** can align it when both receivers capture the boundary. Sequence context is a hypothesis that one two-receiver capture could confirm or kill.

## Item 10: useful two-receiver science without absolute event alignment

These conclusions need **no** cross-receiver time mapping. Each holds whatever the alignment status:

| Conclusion | Why it is alignment-free |
|---|---|
| Per-receiver timing inside its own clock: A0/A1 periods, the A1 run length, the time from the last A0 to the first A1 on the same receiver, channel dwell and hop periodicity on each monitored channel | One clock per measurement |
| Content relations across channels: operational packet counters and pairs seen by R1 on one channel and by R2 on another establish hop-order relations (counter c on ch X, then c+1 on ch Y) from the bytes alone | Packet content, modulo the counter cycle |
| Coverage and existence: whether frames ever appear on ch 21 during the capture, and how many frames precede the first observed control frame *on that receiver* | Counts within one receiver; absence is still never inferred from missed frames |
| Coarse ordering, labelled conditional: with the host-time diagnostic, event order between receivers is reportable **only** when the gap exceeds the stated required differential delay plus scatter (e.g. hundreds of ms) | Conditional on an explicit, reported assumption |

The two-receiver step remains useful as **two independent captures** of one session. Its outputs must say which of these kinds each number is.

## Item 11: the minimum additional measurement

One bench session, receive-only, no firmware change, no transmission by the lab (the operator's own transmitter and aircraft bind as normal):

1. **Setup.**
   - Two verified receive-only instruments on **channel 28** for the **whole** bind, with **no retune**. This is what step D now does in practice, because retuning is blocked.
   - Both on the same host, with a µs-resolution host clock (Linux or macOS; not the 15.6 ms Windows tick).
2. Capture from transmitter power-on through A0 → ACK → A1 → flight, plus 10 s.
3. Repeat at least 5 times, including once with the receivers' USB ports swapped and once after a receiver restart.

**What it decides, from the captured data alone:**

| Question | Resolved by |
|---|---|
| Slot shift | the A0→A1 boundary on both receivers. Unique in sessions without boundary loss; checked against the 0x51/ACK replies |
| Timestamp error between receivers | the fine pair residuals at the known shift (validates or refutes `TIMESTAMP_ERROR`) |
| H-TX vs H-RX | the wander correlation between receivers |
| Differential host latency and correlated stalls | envelopes of the two receivers at the known offset (validates or refutes host time as a coarse reference) |
| Receiver-vs-receiver drift | segment intervals across about 20 s or more |

If these measurements support the declared bounds, they can be marked `validated` with that provenance. Only then can a result become `valid`, and only then may step D retune automatically.
