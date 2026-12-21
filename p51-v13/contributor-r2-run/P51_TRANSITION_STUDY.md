# P51 A1→control transition: offline study and capture design

**Scope.** Offline only. No firmware was built, and R2 is unchanged.

**Labels:**
- **DIRECT**: P-51 evidence.
- **FAMILY**: SGF22-family analogy, not P-51 evidence.
- **DESIGN**: a proposal, not evidence.

Fixture paths are relative to `hopdiag-ng/tests/fixtures/c1_hw_20261219/` (commit 63c8ff0, unchanged in this tree).

## 1. Is channel 21 the first operational hop?

**Not established.** Channel 21 is one member of the stock hop set.

- **DIRECT, what the stock control frames do show** (`P51-R1/R2` operational captures; `ctrl_bytes.json`, research/duet-p51-forensics):
  - The stock P-51 control frame has V13's F-35 layout: `ac 01 80 80 80 18 00 10 42` gives throttle, rudder, elevator and aileron in bytes 1–4, mode in byte 5, and 0x10 and 0x42 in bytes 7–8.
  - Byte 0 is `0x80 | tour counter (bits 2–5) | pair bit (bit 0)`. On one channel it steps ac/ad → b0/b1 → b4/b5 → b8/b9: +4 per visit, two packets per visit. Bit 7 is cleared during the session (R1: 16,648 frames), as V13 does when CH6 is used.
- **DIRECT, what they cannot show:**
  - Byte 0 does **not** contain the hop index. Every channel in one tour carries the same tour counter.
  - Which channel a tour starts on cannot be read from any single-channel capture.
  - The traversal order 21→52→36→68 is a timestamp-alignment analysis result (C1_P51_HANDOFF.md), not an instrument result. A cyclic order does not identify a starting channel.
- **SOURCE (V13/R2):** after the A1 burst, `F35_start_flight` sets `packet_count = 0`. The first packet uses `hopping_frequency[(0>>1)&3]` = index 0 = **ch 21** for row 3. This is V13's choice, not a stock observation.
- **FAMILY:** upstream SGF22 (`SGF22_init`) starts data with `packet_sent = packet_count = 0x26` ("TX2:26 TX3:26", from stock dumps) and hops on `packet_sent & 3`. Its first data hop is **index 2**, not 0. A family transmitter starting mid-sequence after bind is documented. That is an analogy and says nothing direct about the P-51.

## 2. Search of all preserved raw data for transition evidence

Method: every line of every capture in `P51-R1-20261220-100101` and `P51-R2-20261220-105630` (79,167 lines: R1 52,074, R2 27,093), with no decoder filter, grouped by line type and by the first 5 post-sync bytes.

- **Line types:** only `@raw`, `@rssi` and `@end`. **Zero malformed, partial or unclassified lines.** No `usbdrop` lines are recorded inline. R2 A048's 1,170 dropped bytes are reported only in its JSON integrity block, so their content is unrecoverable.
- **Bind captures (ch 28):** only bind-address frames (`460a777f42…`), plus single isolated other-prefix frames (R1 A045 `eb46b94d66`, ×1), consistent with noise.
- **R1 A047** (aircraft first, then transmitter, ch 28):
  - 1 A0 (slot 0), then A1 at slots 4 and 5.
  - Then **nothing on ch 28 for 9.7 s**, then two operational-address frames (`6ca5…`) at +9.75 s and +11.9 s, both `rpd=0` (weak).
  - Reading: those two frames are most likely adjacent-channel pickup of normal operation. They are **not** transition evidence, being seconds after the last A1 seen.
  - That capture shows only **2 A1**, against ≥ 9 in R2 A048. Either the stock A1 count depends on power-on order (aircraft first versus transmitter first), or A1s were lost on reception. This is undetermined.
- **R2 A048:** the capture ends during the A1 phase. The first operational capture starts 81 s later (unchanged from the selection report §5).
- **Conclusion:** the preserved data contain **no** recording of the interval between the last A1 and operation on any operational channel. The absence of setup packets is **not** established.

## 3. Capture options with the contributor's hardware

Assumed hardware:
- **Certain:** one IRX4 Plus with receive-only `hdng-rx`, the stock P-51 transmitter and aircraft.
- **Unknown:** a second receiver and a logic analyzer.

Timing figures used:
- A1 period 15.91 ms;
- operational slot about 3.98 ms, two packets per channel per visit;
- tour of 8 slots, about 31.8 ms;
- 4 operational channels;
- ch 28 is not an operational channel.

| Option | Hardware | Sees | Blind | Can it show the first operational packet? |
|---|---|---|---|---|
| A. Fixed ch 28, extended past the A1 burst | 1 IRX4 | All ch-28 traffic: A0, A1, A1 end, any post-A1 frame on 28 | All 4 operational channels | No. It gives the A1 count and last-A1 time |
| B. Fixed operational channel (21, then 52/36/68 in separate power-ons) | 1 IRX4 | All traffic on that channel, any address | ch 28 and the other 3 channels: 75% of operational packets; any packet elsewhere | Only if that channel carries it. With repetitions it gives the tour counter at each channel's first frame, which constrains start counter and first hop **if the start is deterministic** |
| C. Rapid switch 28 → 21 after the last A1 | 1 IRX4 | ch 28 until the switch, then ch 21 | At least 1–2 A1 periods to decide the burst ended (≥ 16–32 ms), plus the host `ch` command and retune (unmeasured; estimated 2–20 ms). In total about 18–52 ms, i.e. **5–13 slots, up to 1.6 tours**, plus the other 3 channels | **No.** The blind interval spans the transition by construction. Back-to-back recordings cannot establish continuity |
| D. Two receivers, ch 28 + ch 21, shared-reference clock alignment | 2 receivers | Both channels without gaps; both clocks aligned on shared A0 receptions (both on ch 28 first, the second retunes to 21 during the A0 phase, before any ACK) to µs precision | 52/36/68 (50% of operational slots) and every other channel | Only if the first packet is on 21. It times the gap from the last A1 to the first ch-21 frame exactly |
| D′. As D, aligned by host timestamps only | 2 receivers | As D | As D, plus about ±1–2 ms ordering uncertainty (USB full-speed polling and OS jitter; unmeasured) | As D, with ±1 slot timing |
| E. Five receivers (28 + 21/52/36/68) | 5 receivers | Every expected channel | Unexpected channels only | Yes, for packets on the 5 channels |
| F. SPI capture inside the stock transmitter | Logic analyzer; transmitter opened | Every register write: channel, address, payload, TX trigger; µs timing | None for that radio, **if** the transmitter uses an external SPI radio chip (unknown; a single-chip SoC has no accessible bus) | **Yes**, the only option that is complete. Invasive and hardware-dependent |

**Recommendation with certain hardware (one receiver).** Run A ×2, once for each power-on order, then B on ch 21 ×5. Then B on 52, 36 and 68, ×3 each. Each run is one stock power-on and bind, captured from power-on to 10 s into operation.

**What this establishes:**
- A1 count and its dependence on power-on order (A).
- Per channel, the tour counter of the first frame seen, and whether it is constant across power-ons (B).
- If one channel's first frame is consistently at tour counter T₀ with pair bit 0, and the other channels' first frames are consistently later in the same tour, that channel is the **probable** first hop and T₀ the start counter.

**What it cannot establish:**
- that no setup packet exists on an unmonitored channel or at an unmonitored time;
- the exact gap from the last A1 to the first operational packet (no common clock between runs);
- anything if the start varies run to run.

**If a second receiver is available,** add D on ch 21 ×3; with three receivers, add D for 28/21/52. **If the transmitter can be opened safely and a logic analyzer is available,** F answers every question in one power-on.

## 4. Machine-readable definition

`p51_transition_capture.experiment.json` (format `hdng-experiment-definition/0-draft`) encodes options A, B and D:
- steps, prompts, repetitions and durations;
- the **only** instrument commands it uses, all on the existing receive-only allowlist (`chip`, `preset`, `ch`, `sync`, `rxraw`, `info`, `stop`);
- the per-run outputs;
- the blind intervals.

It does not add instrument commands, does not transmit, and needs no firmware.
