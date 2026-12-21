> **Superseded on `claude/two-receiver-alignment-completion` (21 Dec, 16:10).** Codex's text below is preserved unchanged as the record of candidate `483d9e2`. Independent findings against it: `takeover/alignment-completion/INDEPENDENT_FINDINGS_483d9e2.md`; current state and verdict: `takeover/alignment-completion/CURRENT_HANDOFF.md` and `FINAL_VERDICT.md`.

# Current handoff

Milestone 2 is in progress on `codex/two-receiver-alignment-repair`, based on takeover `df0ceca`. The historical reproduction and original A048 hashes are recorded. The existing `_monitor_d` keys pairs using the full raw buffer; independent tails block matches. IV-F017, clock domains, ambiguity, algorithm design, GUI integration, broad regression and physical validation limitations still require investigation. Do not treat this checkpoint as an accepted alignment repair. No firmware, USBCTL3, historical capture, or other branch was changed.

Second checkpoint: `reproduce_drift.py` records the measured first-ten-A0 span and extrapolation sensitivity. A048 has degraded integrity and no independently clocked receiver counterpart. Original A048 data was not changed. Protocol byte boundary, timestamp clock domain, ambiguity-safe engine, GUI and broad regression remain open.

Preimplementation contract and synthetic criteria are now recorded in ALIGNMENT_CONTRACT.md. The selected conservative method uses protocol-decoded fingerprints and unique anchors; repeated A0-only evidence cannot certify alignment. Offset and drift may have different statuses.

Implementation checkpoint: the shared conservative engine is in `capture_ng/alignment.py`; `LiveExperiment` uses decoded fingerprints and fails closed on repeated A0. The GUI shows alignment status and bounds. `test_alignment.py` (7 cases) and `test_experiment_dual.py` passed. Broad adversarial validation and export integration remain open.

Regression checkpoint: live experiment, differential, shared contracts, UX, GUI browser and extracted package checks passed. The review-package manifest check is already stale on the takeover base. Remaining work includes competing candidate enumeration among repeated packets, broader synthetic matrix, clock discontinuity handling, capture identity/hashes in alignment result, separate timeline visualization, full combined regression and independent acceptance package. This branch is not ready for integration.

Competing offset enumeration is now implemented with a 20,000-pair cap. Nine engine tests and the dual-receiver test pass. The candidate remains incomplete; no physical dual-receiver positive control has been found.

Packet boundary is now documented from the SGF22 sender and A048 capture: eight decoded A0 payload bytes, variable raw tail beyond the encoded frame. The engine keys CRC-validated decoded fields, not a raw fixed-width slice.

Fourteen synthetic engine tests now pass. The full combined regression is running with the pinned toolchain; its output is outside the repository to avoid capture-inventory contamination.

Corrected A048 replay is recorded in `corrected_reproduction.json`: 900/900/870 competing correspondences for identical/tail-perturbed/missed-first cases; all ambiguous. No retune occurs. Additional independently unique observed features or an external time reference are needed for a physical positive control.

Dual-run evidence now links the alignment result to both captured line hashes in the experiment journal. The focused dual-receiver integration test passed. The pinned combined regression began before this small evidence change; its affected dual test was rerun afterward.

Clock source verified from firmware: local `hal_micros()` at polled RX_DR minus configured airtime. This is not a shared RF clock; polling jitter is unmeasured. The alignment engine deliberately leaves drift unavailable and limits validity to observed anchors.

Historical fail-first check complete: the new negative dual test fails against unmodified takeover `df0ceca` at the unsafe retune assertion and passes on this branch. Raw failure log is preserved compressed.
