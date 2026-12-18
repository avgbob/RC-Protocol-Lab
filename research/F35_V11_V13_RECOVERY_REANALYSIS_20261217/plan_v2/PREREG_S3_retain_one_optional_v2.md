# Pre-registration S3 (revision 2, OPTIONAL): interleaved retain-one, step-1 channel kept

**Status:** committed as a pre-registration only. **NOT AUTHORISED.** The 17 Dec approval covers Stages 1 and 2 only.
- A firing trigger makes this stage *eligible*. It still needs your separate approval after Stage 2's results have been reported.
- Grok's stock-timing reconstruction runs in parallel and may make this stage unnecessary.
- It replaces PREREG_A.

## What it is, and what it is not

- **What it is:** retain-one with **three channels suppressed and one kept**, which is `TMAP` comp 2 with a 504-slot cut.
  - The kept channel is the receiver's step-1 channel.
  - The test probes *when the receiver arrives on that channel*: the step clock and its position relative to the transmitted traversal.
- **What it is not:** single-channel interference. The anchor-only case (anchor lost, three channels available) **cannot be produced by HOPDIAG 3.4.1** (capability check §1).
  - Results from this stage are not reported as the anchor-loss latency of V11 or V13.
  - The 67.5 / 51.6 ms anchor-loss figures stay model-derived whatever S3 shows.

## Trigger (decided before Stage 2 runs)

**S3 becomes eligible (for a separate approval decision) only if Stage 2 leaves the mechanism uncertain:**
- P1 is INCONCLUSIVE; or
- P2 (model under the V13 traversal) is NOT_M40 or INCONCLUSIVE; or
- the negative control fails, and its cause has been found and fixed.

**Do not run S3 if P1 and P2 both return M40.**
- In that case the mechanism S3 would test is already covered by 519 existing retain-one trials and by the prospective Stage 2 result.
- A further retain-one run would only add precision to an exploratory, unrealistic interference geometry.

## Design (same framework as Stage 2)

| Item | Value |
|---|---|
| Identity | 08 00 92 (selector 2) |
| Arms | T = TABLE (`order=2`), A = ASC (`order=0`, V13), N = ASC duplicate (negative control) |
| Firmware commands | `tmap 1 2 3 0` (step-1 rank for each anchor rank), `sr 504 0 0 0` |
| Session | `runcfg 4 mode=S ident=92 comp=2 order=<0|2> rounds=4`: 4 controls + 4 retain trials |
| Blocks | 8 blocks of (T, A, N) in random order, seed `0x53A11CE` |
| Exact allocation | 8 sessions per label; per label 32 retain trials + 32 no-cut controls; 96 + 96 in total |
| Duration | 24 × (5.6 + 8 × 5.04 s) ≈ **18.4 min**, plus prelude. This is why S3 is optional |
| Outcome | First reply on the kept channel, measured from the last **transmitted** anchor packet (the step boundaries lock to it) |
| Analysis | As Stage 2, §4: block-level statistic, exact within-block label permutation (256), CI by inversion, TOST ±7.94 ms, censoring rule, negative-control gate, anchor balance reported. The clock decision (P1/P2 rules) is applied to these trials too |

## Predictions (model M40) and power (`f35s3_sim.py`, 150 simulations)

| | Value |
|---|---|
| Predicted mean latency to the step-1 channel | TABLE (V11) 51.6 ms, ASC (V13) 67.5 ms (17/27/37-slot catch pattern) |
| A − T estimate | +13.4 ± 5.1 ms |
| A − T outcome | DIFFERENT (A slower) 63 %, otherwise INCONCLUSIVE |
| N − A outcome | DIFFERENT 3 % |
| Option with 3 rounds (14.3 min) | Power 55 % |
| For 80 % power | About 12 blocks (≈ 28 min) |

## Decision table

| Outcome | Interpretation |
|---|---|
| A − T DIFFERENT, A slower; clock decision M40 | The retain-one geometry behaves as predicted under the V13 traversal. Support for the model-derived anchor-loss disadvantage of V13 increases, but it is still not a measurement of anchor-only loss |
| A − T DIFFERENT, A faster | Contradicts the model. Withdraw the V13 anchor-loss prediction |
| A − T EQUIVALENT | Contradicts the model, which predicts +16 ms. Withdraw the prediction |
| A − T INCONCLUSIVE (37 % expected even if the model is right) | No claim |
| Negative control DIFFERENT | Void; investigate |
