# Final verdict: corrected candidate, awaiting independent acceptance; no physical validation

## On Codex `483d9e2` (independent review, before any change)

**Not acceptable as an alignment engine.** It correctly fails closed on the A048 repeated-A0 replay, removes IV-F016, and never reports a drift. But:

- it reports `valid` for two captures that share no transmission (a **60 ms** error, AR-01);
- it hides competitors at bin boundaries (AR-02) and ignores near-equal ones (AR-03);
- it averages clock steps (AR-04);
- it rests on an unsupported 10 µs bound and never checks it against the data (AR-05);
- it accepts NaN, infinite, boolean and string configuration, and can crash its monitor (AR-08);
- its monitor goes permanently `invalid` after about 65 s (AR-11);
- its tests mirror its own assumptions (AR-09).

For the SGF22 bind stream it can never succeed (AR-10). Details: `INDEPENDENT_FINDINGS_483d9e2.md`.

## On this correction (`claude/two-receiver-alignment-completion`)

**A candidate only, written by the reviewer of `483d9e2`, therefore not independent. Not self-certified.** It needs the independent acceptance described in `INDEPENDENT_ACCEPTANCE_REQUEST.md`.

**What it establishes in software.** Every demonstrated defect has a permanent regression test, including the mandatory 60 ms negative control. All 26 probes have v2 tests. All pass, as do the property tests and 2,400 simulated replays with 0 wrong accepted intervals.

**What it can conclude today.**
- `valid`: **never**, because no declared bound is validated.
- `conditional`: possible only when both receivers capture the SGF22 A0→A1 boundary without loss. It never authorises the retune.
- The repeated A0 stream alone: **ambiguous**. The A048 negative control holds.

**Physical alignment: NOT established.** No simultaneous two-receiver capture exists. The minimum measurement that would settle the slot shift, the inter-receiver timestamp error, the source of the A0 wander, differential host latency and drift is one receive-only two-receiver bind session on channel 28 without retune (`INVESTIGATIONS.md` item 11). Until then, step D runs as two independent captures (retune blocked). Its useful outputs are the alignment-free ones (`INVESTIGATIONS.md` item 10).
