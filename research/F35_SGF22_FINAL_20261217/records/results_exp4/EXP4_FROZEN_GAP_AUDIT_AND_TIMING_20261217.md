# HOPDIAG3.4 experiment 4: frozen-gap validity audit, identity check, timing results (2026-12-17)

Raw data preserved unchanged: `hopdiag34\lab\bench-1217-v34\raw_20261217_144341.log`. The snapshot analysed has
SHA-256 fb75777c29fc4e19ad7594f52a5fecca2e414dd87ca2f522c88eb1f38250c0bb. No validity flag was overridden.

## 1. Identity

The raw B records at 20:08:49 and 20:09:25 UTC read `B,...,1,08,92,ack,...,00` (id0 08, id2 92, id1 00). Every
experiment-4 session (raw sessions 15-29) follows that bind, and no other bind falls between them. **Experiment 4 ran on
preset identity 08 00 92, not on 08 05 92.** The 15:10 amendment named the wrong identity. The cycle (ascending,
24-39-55-71) and the reply rates it quoted are those of 08 00 92. The correction is in
`HOPDIAG34_EXP4_CORRIGENDUM_20261217_1535.json`. `f35sr_analyze.py` now labels each trial with the full bound identity
from the B record (column `ident_full`). Re-labelling the whole 3.4 log confirms the earlier session split: 09 00 91
(sessions 0-2), 08 05 92 (3-5), 08 00 8F (6-7), 08 00 91 (8-9), 08 00 92 (10-23 in analyzer numbering).

## 2. Why every frozen-blackout session was 9/12 invalid

| | per session (16, 40, 48, 64, 80, 96, 112, 128 ms) |
|---|---|
| no-cut controls | 3 of 3 valid (reason 0, 0 overruns, 0 TX timeouts) |
| blackout condition | 3 rounds x 3 attempts = 9 trials. All 9 invalid with reason 2 (TXTO), `txto = 1`, `ovr = 0` |
| advancing blackouts (12, 20 slots), probe cadences (1, 3, 8, 11) | all valid |

Per-slot records (W) for each of the 72 frozen-gap trials show:
- The tour timestamp jump is exactly D (16000 ... 128000 us, at most +1 us). The SEND deviation of the resume slot is
  0 or -1 us, so the intentional-gap accounting is correct and there was no scheduler anomaly.
- The sequence counter is frozen: it steps by 8 across each gap (one tour, no advance during the gap). The control PID
  pattern is unchanged.
- The **first packet after the gap (slot 0, channel 24) is a TX-complete timeout (`t`) in 72 of 72 trials**. That is
  the single counted TXTO that makes each trial invalid. No other slot has one.

Cause, from the code: during a frozen gap the radio stays in TXRX_OFF, which on the nRF24 means power-down
(`CONFIG = 0`). The next send powers up and keys after the usual 130 us. After 2-3 ms of power-down (normal slots) that
is enough. After 16 ms or more, the crystal oscillator has to restart (about 1.5 ms on the nRF24L01+), so TX_DS does not
arrive inside the 600 us TX timeout. The firmware logs `t`, skips that slot's listening window, and the next send
flushes the TX FIFO.

**Verdict:**
- This is a genuine RF execution deviation: the first post-gap packet was late or not sent, and that slot had no
  listening window.
- It is **not a validity-classification defect**. TXTO reports it correctly. The trials are invalid as declared and
  remain so.
- It is a design defect of the frozen-gap feature: it makes every frozen-gap trial invalid by construction, so it
  blocks frozen-blackout testing.

The same `t` follows all 15 of the 64 ms blackouts in the 3.3 log (row 8 of the evidence matrix). They were in state
GAP, which is not counted, so they were marked valid. Their first post-gap packet was lost in the same way. Gaps
during acquisition (state 2) do not show it, because the bind path waits longer.

Fix (needs a firmware rebuild, not done): wake the radio to standby (`PWR_UP = 1`, CE low, nothing transmitted) about
2 ms before the gap ends, so the first post-gap packet keys normally. No frozen-blackout run has been scheduled since.

## 3. Timing results (descriptive only)

The frozen-gap trials are invalid, so **declared test C1 is not evaluable as confirmatory.** The figures below are
descriptive. The lost packet delays a possible reply on channel 24 by at most one slot (3.97 ms; the second packet of
the pair, slot 1, was normal).

**Is the 25 % null appropriate? No.**
- The resume schedule is fixed: the gap always starts at a tour boundary, and transmission resumes at slot 0 with
  24, 24, 55, 55, 39, 39, 71, 71.
- The pre-gap anchors were not randomised: all 96-128 ms trials had anchor 39.
- So under "no dependence on D", the first-reply channel is not uniform over the four cycle positions.
- An opportunity- and anchor-preserving null (D labels permuted within anchor) expects 28 % hits, not 25 %.

**Declared prediction round(D / 31.76 ms) steps: 34 of 72 hits (47 %).**
- Permutation p < 5e-5 against the opportunity-preserving null, so step counts do depend on D.
- But the prediction misses systematically. Observed steps lag it: 48 ms gives 1 step where 2 was predicted, 80 ms
  gives 2 where 3 was predicted, and 112-128 ms gives 3 rather than 0 (a full cycle).

**Steps as a function of total silence** (last reply before the gap to first reply after it; 72 frozen trials):

| steps along the cycle | n | silence, ms (min / median / max) |
|---|---|---|
| 1 | 20 | 52 / 68 / 104 |
| 2 | 26 | 84 / 116 / 151 |
| 3 | 22 | 128 / 144 / 176 |
| 4 (back on the anchor) | 4 | 172 / 188 / 219 |

**Advancing blackouts** (valid, 6 trials): 47.6 ms gave 2, 1 and 0 steps; 79.4 ms gave 3, 2 and 2 steps. These are
consistent with the frozen data at equal silence. With 6 trials, frozen and advancing transmitter state cannot be
distinguished.

**Probe cadence** (valid, 12 trials, kept channel 2 steps on). The first reply on the kept channel comes at the first
probe after an arrival time that does not depend on probe density:

| path | N = 1 | N = 3 | N = 8 | N = 11 |
|---|---|---|---|---|
| 39 -> (55) -> 71 | 71.5 ms (x3) | 95.3 ms | 95.3 / 127 / 127 ms | 87.3 ms (x2) |
| 71 -> (24) -> 39 | - | 47.6 ms (x2) | - | 87.3 ms |

Arrival is about 70 ms after the cut for 39 -> 71, and about 45 ms for 71 -> 39 (which passes through 24). Denser
probing does not bring the reply earlier, so there is no sign that probes before arrival advance or reset the receiver.
Effects after arrival were not tested.

**Mechanism assessment (descriptive):**
- **Opportunity-limited: contradicted.** The receiver advances during gaps with no transmissions at all, and further
  with longer gaps, while the transmitter resumes in an identical state.
- **Strict tour-locked free-running (one step per 31.76 ms): poor fit.** It gets 47 % of trials; the best single-rate
  fit is about 40-50 ms per step after an initial hold, and that parameter is not identified.
- **Receiver-clock timeout scanning (or a hybrid): supported.** The step rate appears to depend on the path (faster
  through 24).

Experiment 4 does not resolve the receiver's actual timeout constants. A valid frozen-gap rerun needs the wake-up fix.

## 4. Lowest-channel effect (existing records only, 78 209 locked kept-channel windows from 3.3 and 3.4)

Reply rate on the kept channel after the receiver locked, by **physical channel**, across identities and rows:

| channel | identities (rate) |
|---|---|
| 12 | 8E 0.68, 93 0.70, B1 0.77 |
| 15 | 8F 0.45, 94 0.59 |
| 18 | 90 0.59, 95 0.54 |
| 21 | 91 0.54, 96 0.54, OWN 0.52 |
| 24 (lowest of row 4) | 92 0.84, 97 0.80, 08 05 92 0.80, 09 00 91 0.83 |
| 49 | 90 0.42, 95 0.50 |
| 52 | 91 0.65, 96 0.78, OWN 0.66 |
| all others | 0.77-0.87 |

- **Physical frequency explains it.** The same channel gives the same rate in different identities and rows. The
  weakness sits at channels 15-21, and also at 49 and 52, which are not the lowest in their rows.
- **Frequency rank does not.** 24 is the lowest channel of row 4 and is not weak. 12, lowest of row 0, is only mildly
  weak.
- **Slot position does not.** In the same slots 0/1, 24 gives 0.81 and 12 gives 0.73, while 15-21 give about 0.5. The
  strong channels are flat across all 8 slot positions (0.81-0.82). On 08 00 92, kept channel 71 probed in every slot
  position gave 0.81-0.86 (probe N = 1).
- **Sequence state cannot be separated from slot position** in these records (seq0 is always a multiple of 8). The
  strong channels show no sequence dependence.
- **Channel spacing is ruled out.** It is about 15-16 in every row and cannot separate 15/18/21 from 12/24.
- **Caveat.** 15, 18 and 21 were only ever kept in slots 0/1, so for them specifically slot position is not
  independently excluded.

Recovery-timing residuals of ±1 tour are not explained by this. The onto-24 residuals have opposite signs (97: -1;
09 00 91 and 08 05 92: +1), and 24 has good reply rates. The lower reply probability on 49 and 52 can produce +1-tour
delays by missed opportunities. The timing residuals stay open.

**Short separating test (no firmware change).** Bind 08 00 91 (one power cycle). Keep 21 with probe interval 1
(`SR 504 0 1 0`, TMAP keeping 21), so 21 is transmitted in all eight slot positions and every sequence state. Use 36 as
the matched control, 2 rounds each, about 3 minutes. Physical frequency predicts 21 at about 0.5 in every position;
slot position predicts about 0.8 outside slots 0/1. This replaces the cyclic-rotation idea: mode S has no rotation
control, so a rotation would need firmware, while the probe already moves the channel through every slot position.
