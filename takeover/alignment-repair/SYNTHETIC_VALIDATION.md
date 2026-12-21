> **Superseded on `claude/two-receiver-alignment-completion` (21 Dec, 16:10).** Codex's text below is preserved unchanged as the record of candidate `483d9e2`. Independent findings against it: `takeover/alignment-completion/INDEPENDENT_FINDINGS_483d9e2.md`; current state and verdict: `takeover/alignment-completion/CURRENT_HANDOFF.md` and `FINAL_VERDICT.md`.

# Synthetic validation checkpoint

`python3 hopdiag-ng/host/tests/test_alignment.py` passes seven deterministic tests: fixed offset without drift claim, repeated-payload ambiguity, packet loss, insufficient unique anchors, inconsistent offsets, no overlap and malformed timestamps. These cases are unit-level evidence only. The full acceptance matrix in the assignment remains open.

Adversarial additions: repeated packet aliases can override a low-residual unique-anchor fit, and a short observation window never claims 30-second validity or a drift estimate. Nine engine tests pass. Further clock-wrap, piecewise, outlier and quantization cases are still pending.

Further deterministic cases pass: positive and negative drift that exceeds the fixed-offset bound is refused rather than silently fitted; burst loss and partial overlap recover the known offset when unique anchors remain; duplicate fingerprints without unique anchors return ambiguous; clock reset/wrap without a declared unwrap is invalid; bounded timestamp quantization remains valid. Total engine tests: 14. These are software ground truths, not RF ground truths.
