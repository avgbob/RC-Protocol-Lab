# HOPDIAG-NG passive discovery engine (receive-only)

`host/passive/` holds a deterministic engine that discovers an unknown 2.4 GHz link. It does this only by listening,
using an unmodified mpm-v2 bench (ZBDongle-P). There is no AI at run time. The engine:

- chooses every acquisition itself;
- asks the operator for physical actions (power a device, move a control);
- records the reason for each decision;
- labels every conclusion MEASURED, DERIVED, INFERRED or UNRESOLVED.

Nothing is transmitted. The instrument back-ends refuse any command that is not a receive command.

## Run it

```
# no hardware: replay of the 2026-12-18 acceptance corpus, with report and score against the manual findings
python host/hdng_passive.py replay tests/acceptance_corpus/20261218 --out runs
python gui/guided_server.py replay tests/acceptance_corpus/20261218 --out runs          # same, in the browser

# the real bench (receive-only; operator prompts in the browser)
python gui/guided_server.py live --port COM7 --mpmv2 <mpm-v2 checkout> --out runs --controls throttle:oneway,steering:centred
python host/hdng_passive.py live --port COM7 --mpmv2 <mpm-v2 checkout> --out runs      # console prompts
```

Each run writes a folder `runs/PASSIVE_<mode>_<time>/` containing:

- `result.json`: the engine output;
- `report.{json,md,html}`: format `hdng-discovery-report/1`;
- `evaluation.json`: only for a replay with manual findings;
- `progress.jsonl`;
- the transcript, for live runs.

## Questions and how the planner answers them

| Q | Question | Acquisitions chosen |
|---|---|---|
| Q1 | Energy that the operator's action switches on | Full-band survey with the device off, then on. If the contrast is unclear, a close-range survey at a less sensitive threshold. Candidates are ranked by **added busy time**, not max-hold rise. |
| Q2 | Burst airtime | Energy trace on the candidate. Gives the bit-rate prior. |
| Q3 | Bit rate | Information-gain planner over the rates (preamble-sync captures). Corpus gaps and refusals are recorded and not retried. |
| Q4 | Sync | Earliest unique word in the constant run. After framing, re-anchored to the 32 header bits before the block. Rotations of that word found in the header are tested (**alignment-equivalence test**). |
| Q5 | Capture length | Framing captures take 2× the burst estimate. Timing captures take the **shortest length that holds the block**, from the instrument model. |
| Q6 | Framing | Plain CRC search (CRC-8/16, plain / PN9 / inverted), first on the preamble-sync captures. Then the TI FEC search with exhaustive fallback. What the outer check covers. Embedded second check, reported in its standard form. |
| Q7 | Variation | Identical frames cannot validate a check, so the engine asks for the bind, then the link, then a moved control. |
| Q8 | Transfer | A validated configuration is applied to the other phases as a pre-specified hypothesis. Chance bound: C(T,h)·2^-16h over distinct blocks. |
| Q6b | Membership | The validated configuration on every energy candidate and on every advertised channel. Each channel gets a role from `emitters.py`. |
| Q9 | Fields | Guided steps. Bytes are attributed by the **contrast between the positions of one control** (total-variation distance). Byte roles over the whole guided sequence (`byte_roles.py`): constant / **state** (few values held in runs) / dominant with **episodic** or sporadic variants / variable. All thresholds are relative to the observed frames. |
| Q10 | Timing | Period per contiguous run of arrivals; frames per dwell; duplicate observability. |
| Q11 | Other emitters | Receiver-alone phase. The search starts at the channels where weak frames with a foreign identity were seen, and moves outward until the strongest channel is bracketed. |
| Q12 | Identities | 3-byte identity candidates across families; shared values; bytewise sum / xor relations. Labelled DERIVED from one pairing. |
| Q13 | Consistency | Frames identical to the transmitter's in a phase declared without it are flagged as a state mismatch, not reported as a new emitter. |

## Emitters, channel roles, windows (`host/passive/emitters.py`)

Nothing below is built in. Every period is searched (Rayleigh statistic on a fine log grid; the fundamental is the
largest period that scores within 85 % of the best).

- **Base interval** of a family on a channel.
- **Activity windows.** The window period, active and silent durations, and the silence expressed in frame intervals.
- **Channel roles per content family:**
  - `primary`;
  - `off_channel_copy`: at least 15 dB weaker, and/or gated by a periodic process that the primary does not show. That
    includes the case of one frame per gating window, where the copy's own interval is a non-integer multiple of the
    primary's;
  - `hop_channel`: comparable level, frames at other times on the same slot grid, or another repeat interval;
  - `unresolved`.
- **Devices.**
  - Concurrent families: their own refined periods, and phase locking of one family's arrivals to the other's grid.
  - Sequential families: the same base interval (the transition is a state change).
- **Interpretations**, for example "the silence may be receive-listening". These are kept apart and labelled
  INFERRED.

## Acceptance corpus and results (2026-12-18)

The corpus is in `tests/acceptance_corpus/20261218`. It holds the verbatim logs, gzipped and hash-checked:
AUTO_SCAN_01, HOP_CHANNEL_VALIDATION, the RX_BEACON sweep (ch 48..53) and the V0 runs.

`states.json` records what the operator declared at each step, taken from the log markers. `manual_findings.json` holds
the 14 manual findings. That file is used only to score a run after it has finished.

The replay instrument (`ReplayInstrument`) answers each request from recordings of the same declared phase, rate and
channel:

- A different sync word or length is **re-synchronised from the recorded bits**.
- What the recordings cannot answer is a **corpus gap**, never "nothing on air".

**Replay result (results/passive_20261218):**

| Measure | Result |
|---|---|
| Manual findings (14) | 12 reproduced, 2 partial |
| Acquisitions | 66 |
| Instrument time | about 380 s |
| Operator actions | 14 |
| Corpus gaps | 36, all reported |

What it reproduced: ch 50 (bind) and 250 kbit/s; address E6E7E7E7E7 as what the outer check covers; the
cfcfcfcf ≡ e7e7e7e7 one-bit shift; ch 52; the outer check (CRC-16/CCITT, effective init 0x130F); the inner check
(CRC-16/MODBUS over bytes 5..11 at bytes 1/12); throttle at byte 5 and steering at byte 8; the period (4998.7 µs on the
dongle clock); the start-up-only frames; the receiver frame on ch 51 (ID 63E1E7, superframe 109.6 ms, silence 38.8 ms,
copies on ch 50 and 52); and 22E456 + 63E1E7 = 85C53D.

The two partial findings:

- **Off-channel copies.** The search brackets ±2 channels, so ch 48 was never visited.
- **Capture length.** The engine chose the 31-byte capture and reports a duplicate frame as unobservable. It cannot
  evaluate the 40-byte claim without the 1312 µs spacing.

### CH51 blind benchmark (`host/passive/bench_ch51.py`)

The engine reached CH51 at channel step 3. The search started from 2 weak frames with a foreign identity in the 15:58Z
start-up capture. Manually, CH51 was reached at 18:59Z, as the 4th channel of the operator's sweep.

Ablations of where the search starts:

| Search starts from | CH51 reached at |
|---|---|
| Evidence hint (weak foreign frames) | step 3 |
| Link channels only | step 3 |
| Advertised channel table | step 6 |

Limit: the replay can confirm choices only inside the recorded set (ch 48..53 with the receiver alone). An energy-first
search in that phase was never recorded, so it cannot be evaluated.

### Channel-confidence corpus (Grok 4eb1dee, 41 observations; `host/tests/test_channel_confidence_corpus.py`)

The corpus is vendored unmodified and hash-checked. Of its 41 observations:

- 16 are classified from the raw logs in this corpus;
- 25 are classified from level features only (their logs are not available here). The corpus's `rayleigh_r_102_4ms`
  field is not used.

Result: 39 agree, 2 unresolved, 0 contradicted. The two unresolved observations are cum_seg08 (10 raw captures, none
valid) and cum_seg12 (8 dB below the peak, which needs timing evidence).

Derived from the data:

- CH51 superframe: 109.664 ms;
- CH51 silence: 38.765 ms;
- gating of the copies: 102.38–102.41 ms.

### Held-out synthetic scenarios (`host/tests/test_emitters_synthetic.py`, 100 draws each)

The parameter ranges exclude the corpus values.

| Scenario | Accuracy |
|---|---|
| Gated off-channel copies | 1.00 |
| Ungated copies | 1.00 |
| Genuine hopping (round-robin and repeating pseudo-random) | 0.98 |
| Intermittent superframes | 1.00 |
| Two independent emitters on one channel | 1.00 |
| One device, two frame types | 1.00 |
| Hopping plus copies | 0.96 |

Role confusion: 7 hop channels unresolved, 1 called a copy, 1 called primary, out of 2,105 channel roles. These numbers
show how the method behaves on the simulated scenarios. They are not a general accuracy figure.

### Unseen simulated transmitters, live code path (`host/tests/test_passive_unseen_sim.py`)

The test runs the real mpm-v2 host library and adapter against the emulated bench.

| Transmitter | Result |
|---|---|
| gfsk250k: 12-channel hopping, uncoded CRC-16/0x8005, PN9 | Rate and check found; sync re-anchored to the true word; 10 of 12 channels found, all classified as hopping; 108 ms tour |
| esb2m: 2 Mbit/s ESB, 9-bit PCF, CRC-CCITT | Rate and check found; all 4 hop channels classified as hopping; 20 ms tour with 2 frames per dwell |

This test found and fixed a live-path defect: lines arriving late from the previous capture were attributed to the
next channel. The queue is now drained, and lines for another channel are dropped.

## Known limits

- One instrument: no simultaneous captures. Leakage versus hopping is decided from level and timing on one instrument
  clock, not from simultaneity.
- Capture re-arm time is ASSUMED to be 200 µs. The data gives only an upper bound.
- Field attribution needs the operator's statement of which controls exist.
- Framing families covered: uncoded CRC (plain, PN9, inverted) and TI FEC (K=3 conv + 4×4 + PN9). XN297-scrambled links
  use the older blind engine (`host/blindrf`). DSSS and other modulations are not covered.
- A previously unseen **real** transmitter has not been run yet. That needs the operator's hardware run (receive-only).
