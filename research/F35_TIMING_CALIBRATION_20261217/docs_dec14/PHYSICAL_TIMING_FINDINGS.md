# F35 physical timing calibration: findings (bench, 2026-12-14)

**Setup:**
- Firmware: `f35cal 3`, driver `current` (src `36d77b8`, emu `3538f18`).
- Hardware: IRX4 Plus on COM4, Q X7, aircraft bound, EDF disconnected.
- Method: experiments submitted through the f35bridge. The validated defaults (W125/P95/D600/R700) were restored and verified after every experiment. Flight period 3,970 µs throughout.
- Raw results: `archive/<experiment>/{request.json,result.json,serial_raw.log}`, plus the user's initial manual runs in `archive/manual_initial/`.

**Notation:**
- **W:** first TX-completion check after SEND.
- **P:** poll interval after that.
- **D:** TX deadline.
- **Pair rate:** valid replies at the two reply positions ÷ scheduled opportunities. All reply counts include every position; replies outside the pair are reported separately (0 except in the P=20 disruption).

## 1. TX completion time (current driver)

**First-check success at W** (P=95, cold slots):

| W (µs) | ≤485 | 490 | 495 | 500 | 502 | 505 | 510–530 |
|---|---|---|---|---|---|---|---|
| First-check success | 0 % | 36.8 % | 52.0 % | 99.52 % (29 misses / 6,000) | 100 % (0 / 20,000) | 100 % (0 / 106,000) | 100 % (0 / 56,000) |

- **Spin (P=0, about 10 µs per check):** detection 497–520 µs; bins 496–503 about 29 %, 504–511 about 64 %, 512–519 about 8 %.
- **Edge:** completion is complete by about 500–502 µs after the SEND deadline. The CDF shows a step between 490 and 500 µs (about 37 % by 490, 52 % by 495), suggesting two completion populations. A per-slot-type cause is plausible but not resolvable without firmware changes.
- **Timeouts:** none in any P=95/D=600 run.
- **Warm slots (after a TX timeout, radio not powered down) complete later.** With D=W=490, 1,000 of 1,000 warm slots missed. Warm slots never occur at W≥505 with D=600.

## 2. Reception and SPI polling during TX

Paired (strict alternation) differences in pair rate:

| Comparison | Pairs | Mean difference | t |
|---|---|---|---|
| Spin (≈38 SPI reads during TX) − W505 (1 read) | 6 | **−2.5 points** | −5.6 |
| W505 − baseline (5 reads) | 10 | +0.8 points | 1.1 (n.s.) |
| W520 − baseline | 10 | +1.1 points | 1.2 (n.s.) |
| P=50 (8 reads) − adjacent baseline | 3 | −2.4 points | −1.5 (n.s.) |

- **Pooled pair rates:**

  | Configuration | Slots | Pair rate |
  |---|---|---|
  | Baseline | 199k | 0.801 |
  | W505 | 106k | 0.807 |
  | W520 | 44k | 0.807 |
  | Spin | 48k | 0.789 |
  | P=50 | 12k | 0.785 |

- **Opening RX later does not lose replies.** W470–W485 (first check misses, detection at about 570–590 µs) received 0.81–0.83.
- **Environment drift:** the interleaved baseline runs ranged 0.744–0.844. This is why every comparison is paired.
- **Conclusion:** continuous SPI polling during TX reduces telemetry reception by about 2–2.5 points. A few polls (the baseline's 5) have no measurable cost. A single check at W≥505 removes 80 % of the completion polls with no reception change.

### Channel 61 (E13 partial + E15, original RxNum after rebind)
- **W520 − baseline:** 8 pairs, −0.6 points (t = −0.2). No difference; the 2-pair hint from E13 did not hold.
- **Two isolated drops:** to about 0.68–0.70, one in each configuration (E15 pairs 5 and 6). These are environmental.
- **Reliability:** W520 first-check 24,000/24,000; no timeouts; scheduler clean.

## 2b. Legacy driver (`f35cal 3`, drv=legacy, XN297 driver `cac6286`; RxNum B, reply channel 49)

**L01:**
- **Spin detection:** 495–515 µs, mean 503 (current: 497–519, mean 505). Bins 488 / 496 / 504 / 512: 1–3 % / 48 % / 48–49 % / 1 % (current: 0 / 29 / 64 / 8 %).
- **W505:** 100 % (8k slots).
- **Spin reception:** 0.77 and 0.74 against references of 0.83–0.85; the same polling penalty as the current driver.

**L02, first-check success at W:**

| W (µs) | 485 | 490 | 495 | 500 | 505 | 520 |
|---|---|---|---|---|---|---|
| First-check success | 0.3 % | 48.4 % | 88.1 % | 100 % | 100 % | 100 % (2k each) |

**The legacy driver completes about 2–5 µs earlier**, with its edge at or below 500 µs.

**L03:** W520 against the baseline in 6 alternating pairs: **−0.75 points (t = −0.2), no difference.**
- W520 first-check success 24,000/24,000; detection 524–534 µs; no timeouts; scheduler clean.
- Environmental drops: 0.63 (W520) and 0.75 (baseline), one in each configuration.

## 3. Scheduler

- **Baseline first poll late:** the poll at 125 µs always runs about 64 µs late (SEND takes about 190 µs), via the "Short CB" path.
- **W505–W530:** poll lateness ≤ 7 µs. SEND lateness ≤ 7 µs in all runs.
- **P=20 caused 32.77 ms timer-wrap stalls:** an upstream `diff == 0` race. See `SCHEDULER_TIMER_WRAP_INVESTIGATION.md`. Not repeated; P≥50 since.
- **Console slack:** ≥ 2,360 µs in all runs; slack_bad 0, sat 0, hbto/disc 0 (except the intentional S02 test).

## 4. Safety tests

- **S01:** STOP in the middle of a run; K sent within about 0.2 s; defaults verified 0.8 s after the STOP file appeared.
- **S02:** the bridge process was suspended for 13.3 s. The firmware cancelled the run and restored the defaults by itself (`@WARN heartbeat timeout`). On resume the bridge failed the experiment and re-verified the defaults.

## 5. Reply channel

- **Hop channels for this bind:** 15 / 45 / 30 / 61 at positions 0–1 / 2–3 / 4–5 / 6–7.
- **The aircraft replies on one hop channel only:** both packets of that channel, status then empty.

**Timeline:**

| UTC | Source | Reply channel |
|---|---|---|
| 19:57:24 | manual W125/P95 | **30** |
| 19:59:12 | manual spin | **45** |
| 19:59:38 | manual W505 | **45** |
| 20:06 → 20:46 | E01–E12, every run (about 150) | **30**, except E03 run 33 |
| 20:14:28 | E03 run 33 (P=20 stalls) | replies spread over all four channels in pairs (45 most); back on 30 by 20:14:54 |

- **No deliberate interruption** between the manual runs and the bridge runs (user report). The only interaction was turning the radio knob to silence the inactivity alarm.
- **Passive control:** E11b is in progress, followed by distinct interventions (temporary sync loss, aircraft power cycle, transmitter power cycle, explicit rebind).

## 6. Timing candidates (current driver)

| Candidate | First-check success | Margin over the completion edge | Reception vs baseline | Polls removed |
|---|---|---|---|---|
| W505 | 100 % (106k) | about 3–5 µs | +0.8 points (n.s.) | 4 of 5 |
| **W520 (conservative)** | 100 % (92k) | **about 18–20 µs** | channel 30: +1.1 points (n.s., 10 pairs); channel 61: −0.6 points (n.s., 8 pairs) | 4 of 5 |

If a W520 first check ever misses, P95 polls again at 615 µs, which is still clamped by D600, so detection lands at the 600 µs deadline check. A timeout then costs that slot's RX window only.

**W520 is supported for both drivers:** 100 % first check, about 20 µs margin, and reception equal to the validated baseline:
- current driver, channel 30: +1.1 points (10 pairs);
- current driver, channel 61: −0.6 points (8 pairs);
- legacy driver, channel 49: −0.75 points (6 pairs).

**Not yet established:**
- **Temperature and voltage drift of the completion edge.**
- **Subjective responsiveness:** a flight-firmware matter.

## 7. Host-side note

The controller's `lines()` splits buffered lines only when new bytes arrive. A line received in the same USB packet as an awaited line, but after it, is yielded only when the next data arrives. This is harmless for results; it only causes late log timestamps (for example the `@PAR … run=1` after `@RUN`). Fix in the next host revision: drain `self.buf` before each read.
