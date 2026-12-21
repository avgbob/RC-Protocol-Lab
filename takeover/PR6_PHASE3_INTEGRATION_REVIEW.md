# Hosted phase 3 (`grok/hosted-platform-phase3` @ `03b1923`): final integration review (2026-12-21, 14:30 brief)

**Verdict: INTEGRATED.**

- Merged into `claude/unified-protocol-lab-takeover` by a normal merge commit, `c7c0d21`. History is preserved, nothing is squashed.
- PR #6 (phase 2, `a9ab048`) is **not** merged and must not be. Nothing is pushed to `main`.
- The review follows the procedure in `takeover/PR6_INTEGRATION_REVIEW.md` §"Conditions for integration" step 4.
- Reviewer: the takeover session. It wrote none of the hosted code.

| Ref | Commit |
|---|---|
| Candidate | `03b19236d70280b6ec16a1bb2bc76d43e2099c1b` (18 commits ahead of takeover `cedcc1c`, 0 behind) |
| Takeover base | `cedcc1c` |
| Integration merge | `c7c0d21`. Its tree equals the candidate's tree, so every result below is also a result on the candidate |
| Historical candidate (PR #6) | `a9ab048` |
| Pre-correction phase 2 | `6cbc70e` (six original defects) and `858cc80` (four follow-up findings) |

GitHub Actions run 50879443097 on `03b1923` was reported green by the operator (Compose, unit, PostgreSQL). Not re-checked here: the Actions API was not used. Every result below was produced in this workspace.

## 1. The original defects reproduce on the historical commits

**Six original defects, on `6cbc70e`.**

| Defect | How | Result |
|---|---|---|
| P2-001 job recovery (a cancelled abandoned job requeued, keeping the queue slot) | `takeover/hosted/repro_phase2_old_api.py`, written against `6cbc70e`'s own job API | REPRODUCED: status `queued` after recovery; next enqueue refused, queue full |
| P2-002 stale worker results | same tool | REPRODUCED: the second claim gets the same job id; the stale worker's `finish` marks it `succeeded` |
| P2-003 backup integrity | Grok's `test_phase2_review.py` run on `6cbc70e` | REPRODUCED (FAIL: restore loses the evidence table or blob) |
| P2-004 storage enforcement | the old-API tool (`server.py` never reads `HOSTED_MAX_STORE_BYTES`) | REPRODUCED. Grok's test fails only on the changed `serve()` signature there, so it was not counted |
| P2-005 user authorization | `test_phase2_review.py` | REPRODUCED: a contributor records a hypothesis; MCP accepts it; attribution follows the supplied name |
| P2-006 Compose startup | `test_phase2_review.py` | REPRODUCED: an `ENTRYPOINT` swallows the Compose command; the worker inherits the API healthcheck |

**Four follow-up findings, on `858cc80`** (`test_phase2_review2.py`): 17 FAIL, all reproduced.
- Compose interpolates `POSTGRES_PASSWORD` for the SQLite stack (P2-007), and the smoke test uses the default project and `.env`.
- The API thread analyses with `--no-worker` (P2-008).
- Restore extracts unstaged and allows traversal and absolute members; backup follows symlinks (P2-009).
- The store cap is not the configured value on API and worker.

**Integration defects I1–I7, on `a9ab048` against the takeover.**

| Id | Result on `a9ab048` | Result on `03b1923` / `c7c0d21` |
|---|---|---|
| I1 merge conflicts | **Reproduced exactly:** `git merge --no-commit a9ab048` from `cedcc1c` conflicts in 6 files, 16 hunks (`server.py` 8, `jobs.py` 3, `store.py` 2, `ui.html`, `SECURITY_MODEL.md`, `test_hosted_api.py` 1 each) | The candidate contains `cedcc1c`; the merge is conflict-free and the tree is identical |
| I2 UX integration | `deploybadge`, `data-nav="acquire"`, `Apply state:` absent | present (2 / 1 / 1) |
| I3 hosted `/ux/` route | absent | present; whitelist and traversal tests run in `test_hosted_api` |
| I4 deep JSON | **FAIL** (500) in the takeover's own `test_hosted_api.py` | 400 (`test_hosted_api` PASS) |
| I5 export cap | `server.EXPORT_MAX` missing: the test aborts | 413 with `EXPORT_MAX = 10`; no temporary directory left |
| I6 lease API coverage | the API changed (`claim()` returns a tuple); the run stopped at I5 first | ported negative tests: an expired lease with `recover_count` 2 fails, a later job succeeds; a missing blob fails one job, not the worker |
| I7 Postgres layout | `PostgreSQL is an optional profile` FAIL (a design change, not a defect) | test updated: Postgres only in `docker-compose.postgres.yml`, password required |

Evidence: `takeover/hosted/phase3_review_evidence/`.

## 2. The phase 3 fixes, on the candidate

All of these PASS (logs `g3_*.txt`):
- `test_hosted_api`, including the ported negative block;
- `test_phase2` and `test_phase2_review`, which are the P2-001 to P2-006 regressions;
- `test_phase2_review2`, the follow-ups;
- `test_phase3_concurrency`, `_backup`, `_identity`, `_mcp` and `_ops`.

Each regression above fails on the commit that had the defect (§1) and passes here. That is the equivalent negative coverage the takeover review required.

`test_phase3_postgres` exits 0 with "SKIP: HOSTED_DATABASE_URL is unset". **That is not a PostgreSQL pass.** PostgreSQL was not available here. The operator reports the Actions PostgreSQL job green.

`test_hosted_serial`:
- 1 FAIL in the first run ("reconnect reads the mock port again"), at load average 5 on 2 cores;
- 3/3 PASS on re-run.
- Cause, from the test source: line 130 waits for `[data-sha]` to equal the digest, which the *first* capture already satisfies. The check can therefore sample the page while it re-renders after the reconnect. **This is a test-side race, not a product defect.** It is non-blocking and reported to Grok (§6).

## 3. Combined regression on the committed merge `c7c0d21`

`takeover/run_combined_regression.sh` ran with the toolchain present:
- `GCC_BIN` = xPack 8.3.1-1.4, tarball `31338c3b…` verified;
- `BOARD` = 1.3.1, tarball `1b95420a…` verified;
- `P51_MULTI_REPO` = a clone holding `0030585a`, fetched from the operator's DIY fork, branch `sayzon-f35-v13-experimental`.

**Result: overall PASS, 41 of 41 suites, none skipped.**

| Group | Suites |
|---|---|
| Firmware and reference hashes | `usb_audit_run_all` (ALL OFFLINE CHECKS PASSED: R2/USBCTL1/USBCTL2/TFIX1/TI rebuilds and hashes), `c3x_core_corpus`, `c3x_differential`, `restart_invariant`, `dtr_race`, `reconnect_latch_c3x`, `c3x_adversarial` |
| Control host and evidence | `test_p51ctl_link`, `test_p51ctl_experiment`, `test_p51_workflow`, `test_control_state`, `test_transmitter_evidence`, experiment / recorder / reader suites, `test_control_experiment`, `test_control_simulator`, `test_computer_control_runner` |
| Log engines | `test_hopdiag_log_analyze`, `_differential`, `_browser` |
| Hosted | `test_hosted_api`, `test_hosted_browser` |
| Contracts and packages | `shared_contracts`, `review_manifests` (`tools/build_review_packages.py --check`) |
| p51-v13 | scheduler, option logging, decide, host harness (43), `verify_stage1`–`4` and **`verify_stage6`** |
| UX and GUI | `ux_workflows`, `app_gui`, `gui_browser`, `extracted_gui_package` |

Summary: `phase3_review_evidence/combined_regression_c7c0d21_SUMMARY.txt`.

**Not run here:**
- Docker Compose: no Docker daemon. Covered by the operator-reported Actions Compose job.
- PostgreSQL: see §2.

## 4. Unintended changes: firmware control, shared interfaces, offline operation

**Outside `hopdiag-ng/hosted/`, the candidate changes only:**
- two CI workflows, triggered by their own branch pushes;
- `contracts/test_contracts.py`;
- `hopdiag-ng/app/{hdng_app.py, hopdiag_log_analyze.py, ui.html}`;
- three `review-packages/*/MANIFEST.json`.

`git diff --stat cedcc1c 03b1923` is empty for `hopdiag-usb-audit/`, `p51-v13/`, `hopdiag-ng/host/`, `takeover/`, `contracts/schemas` and `SHARED_INTERFACE_CONTRACTS.md`.

**Firmware control.**
- No firmware, reference image, `p51ctl_model.py` or control-host change.
- No added serial write, `getWriter`, `port.writable`, `setSignals`, firmware verb or RF path. Checked by searching the whole diff.
- The 1200-baud refusal now happens before the port is opened.

**Shared interfaces.**
- `contracts/test_contracts.py` only passes the `actor` that `_accept_evidence` now requires, and accepts the added `owner_id` parameter.
- Its assertion (`capture_manifest(...) == []`) and the schemas are unchanged.

**Offline operation.**
- `hdng_app.py` substitutes `__HOSTED__ = 0` and `__AUTH__ = token`. In `ui.html`, `boot()` goes straight to `route()` unless the page is hosted with local accounts, and the token header is sent as before.
- `hopdiag_log_analyze._spawn` now drains both pipes in reader threads. This also changes **offline** analysis: it fixes a possible stall on large output, and the log-analysis suites (analyze, differential, browser) PASS.
- The hosted stack stays loopback by default. `HOSTED_DATABASE_URL` still refuses to start the HTTP server.

**A finding on the takeover side, not in the candidate.**
- Grok noted that `hopdiag-usb-audit/tools/p51ctl_model.py` does not parse before Python 3.12 (line 115, a nested f-string).
- Confirmed with Python 3.11: `SyntaxError`. That breaks offline use with Python 3.10/3.11.
- Fixed separately in a takeover commit after this merge. The change is behaviour-neutral; the c2, c3x and c4 corpora and the differential pass.

## 5. Decision

Integrated as `c7c0d21`, a merge commit with first parent `cedcc1c` and second parent `03b1923`.

USBCTL3 (c4) and TFIX1 are independent of this merge: the candidate touches none of their files. No reference firmware is modified. No hardware testing is authorised by this review.

## 6. To Grok (non-blocking)

1. `test_hosted_serial.py:130`: wait for a state that only the reconnect produces before reading `[data-sha]`. For example, clear the element or add a capture counter.
2. `INTEGRATION_HANDOFF.md` is now historical. The takeover records the integration here.
