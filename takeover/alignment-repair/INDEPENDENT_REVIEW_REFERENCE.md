# Two-receiver alignment review (restarted 2026-12-21; the round-2 draft was lost in the interruption)

**Subject:** Codex `4e11088`, `hopdiag-ng/host/capture_ng/experiment_live.py` `_monitor_d`.
- Receiver 2 starts on channel 28 with receiver 1.
- When 10 A0 frames are "shared", it is retuned to channel 21.
- The A0 timestamps of the shared frames are fitted linearly (slope, offset) to map receiver 2 time onto receiver 1 time.
- Codex marks the alignment `accuracy_validated: False`, correctly.

**Method:** `tools/iv_align_check.py` drives the **real** `LiveExperiment` code with the preserved stock A0 frames from hardware capture A048 (`c1_hw_20261219/P51-R2-20261220-105630`). Output is in `results/iv_align_check.json`. Labels: **EMU** (real code, simulated instruments); **DATA** (preserved hardware capture); **INF**.

**Author caveat:** written by the continuation session, which is also the takeover developer. This is not review by someone who wrote none of the code: Codex wrote it, and this session did not.

## IV-F016: the pairing key can never match on two physical receivers (DATA + EMU, confirmed)

- `_monitor_d` pairs frames by equality of the **whole 32-byte raw receive buffer** (`rec['text'].split()[3]`).
- **DATA.** In A048, bytes 0–16 of the 917 stock A0 buffers take only 4 values: that is the packet. From byte 17 on they differ frame to frame: 77 distinct prefixes at byte 18, 917 at byte 24. Bytes past the packet are receiver noise.
- **EMU:**

| Receiver 2 sees | `retune` | shared pairs | fitted offset (truth 0) |
|---|---|---|---|
| identical 32-byte buffers (the existing test's assumption) | `r2_on_ch21` | 12 | 0 µs |
| the same packet bytes (0–16) with its own noise (17–31), as a second radio would | **`waiting_for_ten_shared_a0` forever** | **0** | none |
| identical buffers, first A0 missed | `r2_on_ch21` | 13 | 0 µs |

- **Consequence:** on hardware, step D would never retune. It fails safe: no false alignment is produced. But the optional two-receiver study cannot run, and `test_experiment_dual.py` passes only because both simulated receivers replay identical lines.
- **My own earlier hypothesis is refuted.** I had expected order-based pairing to shift by one A0 period after a miss. With unique full-buffer keys, pairing is exact, as row 3 shows.
- **But the obvious repair reintroduces that risk.** Keying on the packet bytes leaves only 4 key values for a constant bind payload, so pairing would again be by order. One missed frame on either receiver then shifts every later pair by 15,910 µs. If the miss is the first frame, the shift is uniform and the fit residual is 0, so it is undetectable.

## IV-F017: the drift term cannot be estimated from the pairing window (INF, quantitative)

- The fit uses about 10 pairs at 15,910 µs spacing, so a span of about 143 ms. For a least-squares slope, std(slope) = σ_t / √Σ(x − x̄)², with √Σ(x − x̄)² ≈ 1.44 × 10⁵ µs here.
- With per-timestamp jitter σ_t of 2–5 µs (ISR latency; **not measured**), std(slope) is 14–35 ppm. That is the same order as the crystal offset (±20–50 ppm) it is meant to remove.
- Extrapolated over a 30 s capture, the 1-σ alignment error is about 0.4–1.0 ms: 10–26 % of the 3,980 µs operational slot.
- Alignment at the end of a long capture is therefore not reliable from this fit alone, even after IV-F016 is fixed.

## Recommendations (offline; no RF)

1. **Pair on packet bytes plus timing structure.**
   - Key on bytes 0–16 (address, payload, CRC), not the raw buffer.
   - Resolve the order ambiguity with an anchor neither receiver can miss silently. Either take the first A0 after both receivers are verified listening and the transmitter is powered, or match inter-arrival gap patterns: a missed frame shows as a 31,820 µs gap in that receiver's stream, and the gap sequences must align.
   - Reject the alignment if any pair is off the 15,910 µs grid by more than a set tolerance.
2. **Bound the drift instead of fitting it from 143 ms.**
   - Option (a): keep both receivers on channel 28 for long enough that the slope error × capture length is below a stated tolerance.
   - Option (b): re-anchor at the end. Retune receiver 2 back to channel 28, or capture a shared later event, and fit across the whole capture span.
3. **Test with independent noise tails** (this tool's `noise_tail` case) and with per-receiver frame loss, not with byte-identical replays.
4. **Keep `accuracy_validated: False`** until a two-receiver bench measurement with a known common event validates it. Until then, the transition study's single-receiver steps stay the supported path.
