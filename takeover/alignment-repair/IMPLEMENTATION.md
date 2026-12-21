> **Superseded on `claude/two-receiver-alignment-completion` (21 Dec, 16:10).** Codex's text below is preserved unchanged as the record of candidate `483d9e2`. Independent findings against it: `takeover/alignment-completion/INDEPENDENT_FINDINGS_483d9e2.md`; current state and verdict: `takeover/alignment-completion/CURRENT_HANDOFF.md` and `FINAL_VERDICT.md`.

# Implementation checkpoint

`capture_ng/alignment.py` is a shared offline alignment engine. Callers supply protocol-validated fingerprints, so the generic engine contains no SGF22 byte offsets. It bounds observations to 4096 per receiver, checks monotone timestamps, requires at least three independently unique ordered fingerprints, enumerates candidate anchor offsets, rejects disagreement beyond timing tolerance, and reports an offset interval and finite validity interval. Drift remains unavailable. `LiveExperiment._monitor_d` now feeds decoded address and payload fingerprints and retunes receiver 2 only after a valid result with at least ten unique anchors. A048 cannot meet that condition. The unified GUI shows status, reason, anchors, offsets and uncertainty without implying physical validation.

This is an initial conservative engine. It does not yet establish physical accuracy or handle clock discontinuities, wraparound, multiple piecewise windows, or all export and GUI visualization requirements.

Candidate enumeration now includes all shared-fingerprint correspondences up to a 20,000-pair bound, grouped into explicit time-offset bins. A competing bin with support comparable to the unique anchors makes the result ambiguous even if the anchor fit has low residual. The bounded enumeration prevents quadratic input from exhausting the experiment monitor; excess correspondences return ambiguity.

Each completed dual-receiver run now carries `alignment_evidence` with the versioned result and both immutable capture IDs and `lines_sha256` values. The capture records retain the result independently. The added integration assertion verifies both hashes and the ambiguous A048 verdict; it passed after this change.
