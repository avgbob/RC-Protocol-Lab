# Current handoff: two-receiver alignment completion

**Branch.** `claude/two-receiver-alignment-completion`.
- Created from Codex `483d9e249d7e3b7188720274df05f6162be8f3bc`, which stays unchanged on `codex/two-receiver-alignment-repair`.
- The exact head is given in the final report and must be checked with `git ls-remote`.
- Not merged into the takeover or main.

**Status.** Corrected candidate, **awaiting independent acceptance** (`INDEPENDENT_ACCEPTANCE_REQUEST.md`). Not self-certified. No physical validation.

## Documents (read in this order)

1. `INDEPENDENT_FINDINGS_483d9e2.md`: Phase 2 findings AR-01 … AR-11, committed before any change (`70b51b9`); probes `review_probes.py`, results `results/probes_483d9e2.json`.
2. `CORRECTIONS.md`: each finding → correction → permanent regression test, plus three defects this candidate found in itself.
3. `ALIGNMENT_CONTRACT_V2.md`: final algorithm, uncertainty statement and proof sketch, declared bounds, consumers.
4. `INVESTIGATIONS.md`: host latency (item 2), sequence context and protocol phase order (item 6), alignment-free science (item 10), the minimum measurement (item 11).
5. `VALIDATION.md`: historical and synthetic validation.
6. `GUI_AND_EVIDENCE.md` and `screenshots/`.
7. `REGRESSION_483d9e2.md` and `REGRESSION_RESULTS.md`: exact commands, SHAs and logs. Integration merge: 45/45.
8. `HARDWARE_VALIDATION_PLAN.md`; `FINAL_VERDICT.md`.

Codex's `takeover/alignment-repair/*` documents are preserved, each with a supersession note at the top.

## Operator requirements (15:42) and where each is met

| # | Requirement | Where |
|---|---|---|
| 1 | The 5 ms bound is not established | Not used anywhere; host time is diagnostic only. `INVESTIGATIONS.md` §2 |
| 2 | Latency, buffering, scheduling, polling, correlation | `INVESTIGATIONS.md` §2; `results/host_latency_investigation.json` |
| 3 | Identity, offset, drift and validity kept distinct | Result sections; `ALIGNMENT_CONTRACT_V2.md` |
| 4 | No fixed bins | Gap clustering. `test_Q3_*` |
| 5 | Competitors with fewer matches still count | Any second cluster gives `ambiguous`. `test_AR03_single_pair_competitor_still_counts` |
| 6 | Interval, sequence, inter-arrival and protocol evidence investigated | `INVESTIGATIONS.md` §6; `bind_alignment.py` |
| 7 | Rolling windows | `dual_alignment.Rolling`. `test_AR11_*` |
| 8 | Validation of every parameter; visible, fail-closed monitor | `Q9_Inputs`; `test_monitor_failure_is_visible_and_fails_closed`; GUI alert |
| 9 | Six separate statuses; conditional never retunes | `STATUSES`; `test_conditional_alignment_never_retunes`; GUI |
| 10 | Science without absolute alignment | `INVESTIGATIONS.md` §10 |
| 11 | Minimum additional measurement | `INVESTIGATIONS.md` §11; `HARDWARE_VALIDATION_PLAN.md` |
| 12 | 26 probes preserved; a test per defect | `results/probes_483d9e2.json`; `test_alignment_regressions.py` (one test id per probe) |

## Recommended integration procedure (for primary Claude, after independent acceptance)

1. Fetch both branches and check the heads with `git ls-remote`.
2. On a scratch branch from the current takeover head, run `git merge --no-ff origin/claude/two-receiver-alignment-completion`. No conflicts were seen against `2b9cbe2`.
3. Run the full combined regression with the toolchain and `P51_MULTI_REPO`. Expect every suite to pass, including the 4 new alignment suites (run C reproduced 45/45). `tools/build_review_packages.py --check` should pass without regeneration.
4. Confirm that the independent acceptance names the exact SHA being merged. If the merge needs any change, re-run the alignment suites and send the delta back for acceptance.
5. Update the takeover `CURRENT_HANDOFF.md` Milestone 2 entry:
   - corrected engine `hdng-alignment/2`;
   - retune blocked unless `valid`;
   - physical validation outstanding;
   - next step = the two-receiver bind session of `INVESTIGATIONS.md` §11.
6. Do not mark any bound `validated: true` without the hardware measurement and its provenance.

**Not touched.** Firmware, USBCTL3 (primary Claude), review-package manifests, preserved captures, Codex's branch, the takeover branch, main.
