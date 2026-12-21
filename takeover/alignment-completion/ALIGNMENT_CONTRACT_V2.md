# Final algorithm and uncertainty contract: `hdng-alignment/2` (candidate)

This supersedes the v1 contract in `takeover/alignment-repair/ALIGNMENT_CONTRACT.md` for this branch. The v1 text is preserved. Implementation: `hopdiag-ng/host/capture_ng/alignment.py` (generic), `bind_alignment.py` (SGF22), `dual_alignment.py` (experiment glue).

## Quantities kept apart

| Quantity | Meaning | How it is established |
|---|---|---|
| Packet identity | two observations carry the same validated fingerprint (same decoded bytes) | fingerprint equality; reported as counts only |
| Transmission identity | two observations are the **same physical transmission** | only inside an **alias-exclusion window** from evidence independent of the fine timing. Never from fingerprint uniqueness (AR-01) |
| Clock offset | receiver-2 time minus receiver-1 time of one transmission | per re-anchoring segment: the intersection of per-pair intervals |
| Drift | relative rate of the two receiver clocks | an interval bounded by the first and last anchored segments, intersected with the declared bound. **No point estimate.** Without an informative span: `unavailable` with a reason |
| Validity | where the offset may be used | the anchored segments' receiver-1 intervals. `offset_at()` refuses outside them (no extrapolation). `freshness()` marks old live results `stale` |

## Inputs (all required, all validated)

- `left`, `right`: lists (≤ 8,192 each) of `{t_us: int, fingerprint: str (1..256 chars)}`, strictly increasing, unwrapped, one clock epoch per receiver.
- `timestamp_error_us` and `drift_bound_ppm`: each `{value, validated: bool, provenance: str}`.
  - The value must be finite, non-boolean and positive.
  - Limits: e ≤ 100,000 µs; r ≤ 10,000 ppm.
- `exclusion` (optional): `{offset_us, half_width_us, validated, provenance, basis}`.

## Algorithm

1. Validate everything. Any violation gives `invalid`, with the specific reason.
2. Without `exclusion`:
   - enumerate the candidate pairs (bounded at 20,000) and cluster them;
   - report the clusters;
   - status is **`ambiguous`**. The reason is "more than one candidate", or "a single consistent offset does not establish transmission identity".
3. With `exclusion` (centre c, half-width h):
   - If any fingerprint repeats on either receiver within the window width 2h + 4e, the result is `ambiguous`.
   - Pairs are those with offset in [c − h − 2e, c + h + 2e].
   - Cluster them with gap 4e + 2·r·span.
   - More than one cluster gives `ambiguous`, whatever the support.
   - Each observation must be used at most once, and the order must be the same on both receivers; otherwise `ambiguous`.
4. Re-anchoring:
   - walk the pairs in receiver-1 time and open a new segment every L = 2e/r µs;
   - inside a segment, drift moves the offset by at most e;
   - the running intersection of [oₖ − 2e − r·Δtₖ, oₖ + 2e + r·Δtₖ] must stay non-empty, otherwise `invalid` (clock step or bound violation);
   - each segment's interval is then recomputed about its midpoint;
   - neighbouring segments, thin ones included, must be joinable within r·Δt, otherwise `invalid`.
5. A segment is *anchored* if it has ≥ 3 pairs and a non-empty interval. If none is anchored, the result is `insufficient_evidence`.
6. Drift: if ≥ 2 segments are anchored, the ppm interval is [(lo_last − hi_first)/Δt, (hi_last − lo_first)/Δt] ∩ [−r, r]. It is `bounded` only if narrower than ±r.
7. Status:
   - `valid` if e, r and the exclusion are all `validated: true`;
   - otherwise **`conditional`**, with `conditions` listing every unvalidated input and its provenance.
8. Top-level `offset_us ± offset_uncertainty_us` is the **latest** anchored segment's midpoint and half-width.

## Uncertainty statement

The offset interval is mathematically guaranteed to contain the true offset if three things hold:

- every timestamp is within e of its true event time, on both receivers;
- the relative rate is within r;
- the exclusion window contains the true offset.

**Proof sketch.**
- For a true pair, oₖ = Δ(tₖ) + εₖ with |εₖ| ≤ 2e, and |Δ(tₖ) − Δ(ref)| ≤ r·|tₖ − ref|.
- So Δ(ref) ∈ [oₖ − 2e − r|tₖ − ref|, oₖ + 2e + r|tₖ − ref|] for every k, and therefore lies in their intersection.
- An empty intersection proves that an assumption is false.

**[REP]** Over 2,400 simulated replays (`synthetic_validation.py`), no accepted interval missed the truth. The same holds for the property tests.

**What it does not claim.**
- No probability, no confidence figure, and no accuracy beyond the declared bounds.
- None of the bounds is validated today, so no result can be `valid`.

## Experiment bounds (`dual_alignment.py`, all `validated: false`)

| Input | Value | Provenance |
|---|---|---|
| Timestamp error | **100 µs** | Covers A048's single-receiver A0 grid residual range (−98 … +76 µs) as if all of it were receiver error (H-RX). It replaces Codex's 10 µs, which the same data contradicts. |
| Drift bound | **200 ppm** | Preserved transcripts show device-vs-host rates of −47 … +12 ppm; receiver-vs-receiver rate is unmeasured. |
| Exclusion | ± (P/2 − 4e) around the shift implied by the SGF22 A0→A1 boundary | Protocol reading of `SGF22_nrf24l01.ino` plus A048 grid continuity. |
| Host receipt time | **not used** | Diagnostic only (`INVESTIGATIONS.md`). |

## Consumers

| Consumer | What it does with the result |
|---|---|
| Live monitor (`experiment_live._monitor_d`) | Retunes only on `valid` with ≥ 10 pairs. `conditional` shows `blocked_conditional_alignment`; any monitor exception shows `monitor_failed_no_retune` plus `monitor_error`. |
| Evidence (`alignment_evidence` `hdng-alignment-evidence/2`) | Records the full-capture post-hoc result, the last live result, the monitor error, the declared bounds, the host-time diagnostic, and both capture hashes. |
| GUI (`alignView`) | Shows the status as stated (only `valid` is green), the conditions, transmission identity basis, alias exclusion, drift object and validity intervals. It draws two receiver timelines, mapped only for `valid`/`conditional` and only inside the validity intervals. |
