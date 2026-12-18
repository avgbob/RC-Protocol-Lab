# Optional confirmation: blackout recovery under the V13 order

**Not needed for the V11/V13 decision, and not queued.** It requires the operator's approval before anything is flashed or run.

## What it would close

The receiver model of `FINDINGS.md` §2.2 predicts that after a broadband blackout, recovery is about equal under the V13 and V11 orders:

| Order | Mean recovery after the blackout ends | Worst case |
|---|---|---|
| V13 | 18.3 ms | 35.7 ms |
| V11 | 17.2–21.4 ms | 51.6 ms |

The model has been tested against blackouts only under the table order (E2). This check tests the same prediction under the factory order.

## Design

**Firmware and identity:**
- **Firmware:** the existing **HOPDIAG 3.4.1** USB binary (no build), as in E1/E2.
- **Identity:** 08 00 92, the same as E2. Its factory order is ASC (selector 2); its table order is TABLE.
- **Trial type:** mode S, comp 2, keep none (`TMAP 8 8 8 8`), frozen gaps of 24, 32, 48, 64, 80 and 95 ms, as in E2.

**Arms and allocation:**
- Two arms, ASC (V13) and TABLE (V11), in randomised interleaved blocks within one bound session.
- No rebind between blocks. The order is a live parameter.

**Preregistration:**
- Before the run, record the per-trial prediction from `scripts/rxmodel.py`, given the anchor, its TX index and the gap.

**Analysis:**
- **Primary:** prediction accuracy. The share of trials caught at the first predicted opportunity, per arm.
- **Secondary:** mean recovery latency after the blackout ends, as an equivalence test.

## Sample size

**Prediction accuracy:** E2 gave 19/27 (0.70).
- 32 trials per arm give a 95 % interval of about ±0.16 on each arm's accuracy.
- That is enough to see a collapse of the model under the factory order: accuracy of 0.4 against 0.7 is detected with power about 0.85 (one-sided α 0.05).

**Equivalence of mean recovery:** margin ±10 ms, latency SD about 16 ms (E2: 0–91 ms).
- n = 2·(1.645 + 0.84)²·16² / 10² ≈ 32 per arm.

**Total:** 64 trials, about 6 minutes of trials after one bind and initialisation, using the HOPDIAG procedure that is already ported.

## What it would not answer

- How often channel-selective and broadband losses occur in flight.
- Whether the ~16 ms longer channel-selective recovery under V13 is perceptible.

Both require flight logging or servo-output measurement, not a short bench test.
