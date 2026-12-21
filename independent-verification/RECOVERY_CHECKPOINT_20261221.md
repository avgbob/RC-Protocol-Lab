# Recovery checkpoint: interrupted independent session (2026-12-21 10:41)

The previous independent session ran out of usage after round 2. This checkpoint was written before any new work. It records the state as found.

## Who is continuing, and the independence caveat

This continuation runs in the **same session that is developing the USBCTL1 correction** on `claude/unified-protocol-lab-takeover`. The operator asked for it because the original independent session stopped. As a result:
- reviews of the takeover's correction made here are **second-method checks by the same author, not independent review**;
- they are labelled `SELF-CHECK (same author)`;
- independent acceptance of the corrected image still needs a fresh session or a human reviewer, using `run_regression.sh` and the takeover's evidence.

## Branch state as found

| Item | Value |
|---|---|
| Remote head | `7cb16db36e31ff5fd8c03b89ed90640eae9a1ae5` ("IV round 2", 10:37:57 −0500), on top of `2f3663e`, `580682f`, `831f2f2`, `3ffae9e`, `396a38d`, `4629c6d` |
| Uncommitted work recoverable from the interrupted session | None reachable: its workspace is gone. Only what was pushed survives |

## Diagnostic export

| Check | Result |
|---|---|
| `evidence/p51_diagnostic_export_20261221/P51-Diagnostic-Export-20261221_093358.zip` committed? | Yes, in `2f3663e` |
| SHA-256 of the committed blob, recomputed now | `866a73e7be92f3a24c3743170a1993987ac794c3bea58a0be292228dca9b88d5`, equal to `SHA256SUMS` and `MANIFEST.md` |
| Same hash cited on the takeover branch (`p51-v13/recovered-independent-audit/DIAGNOSTIC_RESULTS.md`) | yes, `866a73e7…` |
| E-0 over all six runs | Committed (`E0_RESULTS.md`, `results/iv_e0_p51_export.json`) |

## Partially completed or unpreserved artifacts

| Artifact | State |
|---|---|
| `TWO_RECEIVER_ALIGNMENT_REVIEW.md` | **Never committed.** `INDEPENDENT_REVIEW_STATUS.md` (round 2) says "started (TWO_RECEIVER_ALIGNMENT_REVIEW.md)". No copy exists on any branch. Treat it as lost: the review restarts from Codex `4e11088` and `test_experiment_dual.py` |
| F-35 historical questions, SGF22 cross-protocol work | Not advanced in round 2, as stated there. Nothing is lost |
| All other files named in the round-2 documents | Present. Names that look missing are takeover-branch files cited across branches (`tools/p51ctl_model.py`, `tests/test_p51ctl_firmware.py`, `P51_TRANSITION_STUDY.md`, …), and they exist there |

## Coordination with the takeover correction (as of takeover `c849ade`, SELF-CHECK)

The takeover implemented its own correction, **USBCTL2**: `p51r2c2`, image `b83eb4cddd992ad9712f00461db2069f344c08d663c1bbcb4947dd18ede52c6d`, 68,044 B. It differs from `patches/IV-F001-F003_usbctl1.patch` (image `e3d40cc6`):

| Finding | IV proposal | Takeover c2 |
|---|---|---|
| IV-F001 | Withdraw if a snapshot (`cur_protocol` + bind bit) is unchanged | Withdraw unconditionally when the pending flag is control's own. This rests on the invariant that radio requests are raised and consumed in one `Update_All()`, guarded by a static test (`takeover/verification/test_restart_invariant.py`) |
| IV-F002 | Scope gate, `NOT_P51`, `REVOKED_SCOPE` | Same codes. The glue also clears `restart_req` out of scope. The c1 storm was measured at one restart per idle pass |
| IV-F003 | Replay = code + `;rep=1`, current fields | Same for state-changing verbs. Read-only verbs (PING, STATUS, CAPS, VERBS) are re-executed, so a retransmitted STATUS is fresh rather than a stale STATUS plus `;rep=1` |
| IV-F012 | Recommendation only | Implemented. Input queued at a host absent→present transition is discarded. libmaple clears its ring only on a USB bus reset, so DTR-only reconnects keep stale bytes |

**Runs of this branch's tools against c2 (SELF-CHECK):**
- `tests/test_iv_usbctl1_findings.py --elf <c2> --fixed`: 8/8 pass.
- On c1 the same tests give 3 expected failures, as before.
- `tools/iv_differential.py --elf <c2> --streams 400`: 20 disagreements, 3 kinds. Every one follows a host reconnect. They are the c2 F012 flush discarding a command the spec model expects executed: it fails safe, and the command is never run. The spec model does not model F012.
- Bind-state: the takeover's analysis (the invariant) and round 2's enumeration of bind-bit changes reach the same conclusion: unreachable for SGF22/F35 under APPLY's `BIND_ACTIVE` gate.

## Next (this branch)

1. Run `run_regression.sh` against c2 once its image is committed on the takeover branch. Record each disagreement as accepted, with the reason, or as a finding.
2. Extend `iv_spec_model.py` with the F012 rule, so that the differential checks the rest of c2.
3. Then: the two-receiver alignment review (restart), F-35 historical items, and the SGF22 comparison (RESEARCH_PRIORITIES 3–6).
