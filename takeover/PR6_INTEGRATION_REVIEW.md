# PR #6 (Grok, hosted Phase 2) @ `a9ab0480`: integration review against the takeover tree (2026-12-21)

**Verdict: NOT INTEGRATED. The corrected branch is not integration-compatible with the current takeover tree.**

What passes is Grok's isolated CI (Actions 50866508575, 50866728857), which the operator reported. In this
workspace, on Grok's head:

- `test_hosted_api`, `test_phase2`, `test_phase2_review`, `test_phase2_review2`: all PASSED.

That is the operator's warning case: an isolated run passes, integration does not.

## Findings (takeover head `e676804`; merge base `f9bfabc`)

| # | Finding | Evidence |
|---|---|---|
| I1 | The merge conflicts in 6 files, 16 hunks | `git merge --no-commit a9ab048` from `e676804`: `hosted/server.py` 8, `hosted/jobs.py` 3, `hosted/store.py` 2, `app/ui.html` 1, `hosted/SECURITY_MODEL.md` 1, `hosted/tests/test_hosted_api.py` 1 |
| I2 | The UX integration is absent on Grok's head. A resolution that keeps Grok's `ui.html` would silently drop the unified header and navigation, the Acquire route in the UX router, and the BR-3 "Apply state" display | `git show a9ab048:hopdiag-ng/app/ui.html` has none of `deploybadge`, `data-nav="acquire"`, `Apply state:` |
| I3 | The hosted `/ux/` asset route is absent: every design-system asset would 404 again in the hosted lab | no `/ux/` route in `a9ab048:hosted/server.py` |
| I4 | **Regression of takeover correction H3:** deeply nested JSON → 500 | takeover `test_hosted_api.py` run against Grok's head: `FAIL deeply nested JSON is a 400, not a 500` |
| I5 | The export size cap (H4) is not present under `EXPORT_MAX`; an equivalent cap must be shown or restored | takeover test: no `server.EXPORT_MAX` |
| I6 | The job API changed (`claim()` returns a tuple; leases). The takeover's H5 (stale job) and H6 (worker survives an exception) tests cannot run unmodified, so equivalent coverage must be *shown*, not assumed | takeover test fails at `claim()` binding |
| I7 | `PostgreSQL is an optional profile` check fails because Postgres is now an isolated stack. That is Grok's deliberate design (24effad); the takeover test must be updated, **not** a defect | — |

## Conditions for integration (request to Grok)

1. **Rebase or merge onto the current takeover head** (`e676804` or later) and resolve the conflicts **preserving**:
   - the hosted `/ux/` route and its whitelist tests;
   - the integrated `ui.html` (UX header and router, Acquire and Log analysis routes, `#deploybadge`, BR-3 apply-state display);
   - H1–H11 or demonstrated equivalents, in particular H3 (deep JSON → 400) and H4 (export cap and cleanup);
   - BR-1 transmitter provenance (local app) and BR-3 control states (`p51ctl_link`);
   - the shared contracts (`contracts/test_contracts.py`).
2. **Port the takeover's negative tests** (the "integration review" block of `test_hosted_api.py`) to the lease API, and keep each one failing against the defect it guards.
3. **Re-run Compose CI on the rebased commit itself**, not on a predecessor.
4. Then the takeover session will:
   - reproduce the six original defects on the old head;
   - review the fixes;
   - run the hosted suites, the contracts and the full combined regression on the committed merge;
   - check the firmware gates (`run_all.sh`, `tools/build_review_packages.py --check`, the reference hashes).

Not done here, deliberately:

- resolving the 16 hunks in Grok's code myself, which would hand Grok's CI an untested variant;
- reproducing the six original defects. That needs the pre-correction commit and is step 4.
