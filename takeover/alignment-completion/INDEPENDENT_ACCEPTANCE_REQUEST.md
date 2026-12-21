# Request for independent acceptance of the corrected alignment candidate

The author of this correction is also the author of the findings it answers, so it is **not** independent. It must not be accepted on the author's word. A separate reviewer should check at least the following.

**Subject.** Branch `claude/two-receiver-alignment-completion`. Take the exact SHA from `CURRENT_HANDOFF.md`, or from the branch itself.

**Diff against the frozen Codex candidate.** `git diff 483d9e2 <sha> -- hopdiag-ng`

## Reproduce

```
python3 takeover/alignment-completion/review_probes.py                    # the 26 probes vs frozen 483d9e2 (5 PASS / 21 FAIL)
for t in test_alignment test_alignment_regressions test_bind_alignment test_alignment_gui test_experiment_dual test_experiment_live; do
  python3 -W ignore hopdiag-ng/host/tests/$t.py; done
python3 takeover/alignment-completion/synthetic_validation.py --trials 300
python3 takeover/alignment-completion/investigate_host_latency.py
python3 takeover/alignment-completion/investigate_a0_sequence_context.py
GCC_BIN=… BOARD=… sh takeover/run_combined_regression.sh /tmp/rc-lab-regression
```

## Challenge

1. **The uncertainty proof** (`ALIGNMENT_CONTRACT_V2.md`). Is the intersection, widened by r·|t − ref|, sound? Look for a case where:
   - a `conditional` interval misses the truth while every declared bound holds;
   - segment re-anchoring or the midpoint recomputation admits an inconsistency.
2. **Alias exclusion from phase order** (`bind_alignment.py`).
   - Can the feasible-shift formula be wrong when a receiver mis-numbers slots: large gaps, grid fit across about 20 s, A1 period ≠ A0 period?
   - Two bind sessions in one capture?
   - A decode error that labels an A0 frame as A1?
   - Is P/2 − 4e the right half-width?
3. **The repeat-within-window check.** Can a fingerprint that repeats with an *unobserved* period shorter than the window defeat it? This is the AR-01 class again.
4. **Clustering gap** 4e + 2·r·span. Can a long span merge genuinely different offsets into one cluster and so hide a competitor? If that happens, does the segment intersection then catch it?
5. **Declared bounds.**
   - Is 100 µs a defensible *assumption* from A048?
   - Should status `conditional` be renamed or further restricted?
   - Is anything presented as validated that is not?
6. **Live monitor** (`experiment_live._monitor_d`): threading, lock scope, the 0.25 s evaluation cadence, rolling-window drops, epoch resets, ACK handling. A `conditional` result must never retune, and every exception must be visible.
7. **Evidence.**
   - Post-hoc alignment uses the segment frames' `dev_us`. Is that the right clock (unwrap, epoch)?
   - Both capture records now carry the result; check that this is acceptable to the capture schema and contracts (`contracts/`).
8. **GUI.** Status wording, the "only `valid` is green" rule, separate timelines, no implied hardware validation.
9. **Alignment-free experiments and the minimal measurement** (`INVESTIGATIONS.md` items 10 and 11): are they scientifically sound and sufficient?

**Expected verdict form.** ACCEPT / ACCEPT WITH CONDITIONS / REJECT, per item, with reproducible evidence.
