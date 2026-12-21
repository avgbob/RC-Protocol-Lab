# Integration handoff — phase 3 merged with the takeover tree

Branch `grok/hosted-platform-phase3` only. PR #6 was not updated and was not merged. `main`, `grok/hosted-protocol-lab`, and `claude/unified-protocol-lab-takeover` were not pushed.

This file is the integration record. The phase 3 notes in `CURRENT_HANDOFF.md` still describe `2c19b2f` and earlier. Do not treat the parent's green run as this merge.

Actions run [50879160800](https://github.com/avgbob/RC-Protocol-Lab/actions/runs/50879160800) on `9af4726150b9be05f7b091afdf2638fba1d685d1` succeeded. That SHA is the merge of takeover `cedcc1c` and does not contain this paragraph. Unit job `157045963860`, Compose job `157045962902`, Postgres job `157045962306`. It was `workflow_dispatch` because the `cedcc1c` merge does not touch the workflow path filter. The same workflow's push run [50879046174](https://github.com/avgbob/RC-Protocol-Lab/actions/runs/50879046174) on `df4a7cb` also succeeded; that SHA is an ancestor, not the tip.

The commit after this paragraph rewrites only `review-packages/*/MANIFEST.json`. Hosted behavior does not change in that commit. `tools/build_review_packages.py --check` matches there. Because that commit is outside the workflow path filter, its Actions run is a separate `workflow_dispatch` on that exact SHA.

| Ref | Commit | Role |
| --- | --- | --- |
| Phase 3 tip before this merge | `2c19b2f2819ff25f06d476507d5b03118aac3df4` | Already pushed. Actions run [50874954001](https://github.com/avgbob/RC-Protocol-Lab/actions/runs/50874954001) succeeded on that parent only (compose `157031313157`, postgres `157031313605`, unit `157031313676`). |
| Takeover review head | `fcb2b5ea88789521dfda60c173262c14772aa942` | `takeover/PR6_INTEGRATION_REVIEW.md`. Verdict there: NOT INTEGRATED. |
| Integration merge of `fcb2b5e` | `b6dd0578651b508556bd72da0f765708c952829d` | First parent `2c19b2f`, second parent `fcb2b5e`. |
| Follow-up merge of `b943927` | `9626d6c9a78ab3c0c88a7d07aa6f20ee013776d5` | R-01 note and USBCTL3 resume only. No hosted code in that diff. |
| Merge of takeover `cedcc1c` | `9af4726150b9be05f7b091afdf2638fba1d685d1` | R-02 through R-05 reproduction notes. No hosted files. Actions run 50879160800. |
| PR #6 / phase 2 | `a9ab0480bb17d89a2c90b56412cd2cff3cfbcc18` | Not moved. |
| Phase 1 | `55f414f9d0f5acd5e87f6c5315f8f33cfd2efb41` | Not moved. |
| `main` | `45136b9` | Not moved. |

## Review conditions

| Id | What the review required | Resolution |
| --- | --- | --- |
| I1 | Six conflicting files | Resolved on this merge. `jobs.py` and `store.py` stay the phase 3 lease implementation. The other four keep phase 3 behavior and take the takeover checks that were missing. |
| I2 | Integrated `ui.html` (`deploybadge`, `data-nav="acquire"`, `Apply state:`) | Present. 1200 baud is refused before `requestPort`. |
| I3 | Hosted `/ux/` whitelist | `server.py` serves only `[a-z0-9_-]+.(js\|css)`, refuses symlinks, and applies the Host allowlist. |
| I4 / H3 | Deeply nested JSON is 400, not 500 | `json.loads` of 100000 nested arrays raises `RecursionError`. That is caught and returned as 400. Depth above 32 after a successful parse is still 400. |
| I5 / H4 | Export cap | The handler uses `min(lab.max_export_bytes, EXPORT_MAX)`. Setting `server.EXPORT_MAX = 10` returns 413. The temporary directory is removed. |
| I6 / H5, H6 | Stale job and a worker that survives a failure, on the lease API | `claim()` returns `(job_id, attempt_id)`. `recover_abandoned()` with `recover_count` already at 2 fails the job and the error contains `not a successful analysis`. The next job can then succeed. A missing blob fails that job and does not stop the worker. |
| I7 | Postgres is a separate stack, not a default Compose profile | The test checks that `POSTGRES_PASSWORD` is absent from `docker-compose.yml` and required, with no empty default, in `docker-compose.postgres.yml`. It was not put back into the default file. |

`contracts/test_contracts.py` was not one of the six conflicts. Its hosted manifest call now passes the actor that `_accept_evidence` requires. `contracts/SHARED_INTERFACE_CONTRACTS.md` and the schemas were not edited.

## What stayed

- Offline standalone: `hdng_app.py` still sets `__HOSTED__` to `0`.
- Self-hosted Docker: loopback, local accounts, SQLite. `deploy.sh` still exits 2 and says nothing was built or started when Docker is absent.
- Optional cloud or AI: Entra and Supabase names still refuse to start unless `HOSTED_IDENTITY_SIMULATION=1` plus issuer, audience, and secret. That check is HS256. It is not Microsoft Entra ID and not Supabase Auth.
- HTTP analysis stays poll-only. `--no-worker` returns 504 and does not call the analyzer. The worker thread is still `hosted-worker`.
- `HOSTED_DATABASE_URL` still makes `server.py` exit 2. `PostgresStore` is still evidence, quota, and jobs, not accounts.
- H records still end at `*HH`. Only CR/LF are removed. A trailing space still fails. Issue 4 stays open.
- No serial write, firmware verb, or RF path was added. Firmware sources and `p51ctl_model.py` were not edited.

## What was not restored from the older hosted server

The takeover copy of `server.py` at `fcb2b5e` still analyzes inside the request and still uses a token-only process. That was not copied back. `recover_stale` was not restored. `claim()` does not return a bare id. `deploy.sh` does not exit 0 when Docker is missing.

## Local tests on this working tree

Python on the machine is 3.10.22. `hopdiag-usb-audit/tools/p51ctl_model.py` line 115 uses a nested f-string quote that is a syntax error before 3.12. Those tests were run with CPython 3.12.15. The model file was not changed to make 3.10 parse it. Playwright browser tests that start `hdng_app.py` were also run with 3.12 as `python3`, because the simulator imports that model.

Logs from this run are in the sandbox only (`/tmp/integration-regression-312`). They are not a GitHub Actions log.

Passed on 3.12 unless noted:

- Hosted: `test_hosted_api` (including the ported negative block), `test_phase2`, `test_phase2_review`, `test_phase2_review2`, `test_phase3_concurrency`, `test_phase3_backup`, `test_phase3_identity`, `test_phase3_mcp`, `test_phase3_ops`.
- `test_phase3_postgres`: process exit 0 with the text `SKIP: HOSTED_DATABASE_URL is unset. PostgreSQL was not contacted. This is not a pass against PostgreSQL.`
- `test_hosted_browser`, `test_hosted_serial`, `test_hopdiag_log_browser`: passed on Python 3.10 with Playwright, which does not import the model. They fail closed on 3.12 if Playwright is not installed for that interpreter.
- Control and evidence: `test_control_state` (8), `test_p51ctl_link` (23, model and the compiled firmware core), `test_transmitter_evidence`, `test_p51ctl_experiment`, `test_p51_workflow`, `contracts/test_contracts.py` (3).
- Log engines: `test_hopdiag_log_analyze`, `test_hopdiag_log_differential`.
- Firmware-core corpus without an ARM toolchain: `test_p51ctl_firmware.py` (44) and `test_model_vs_firmware.py` (1), both with `FWCTL_VARIANT=c3x`. `test_restart_invariant.py`.
- Experiment and recorder host tests that do not need the missing `demo_worlds` checkout, plus `test_experiment_dual` after that fixture path was checked out.
- `tools/ux/test_ux_workflows.py`: 53 checks, 0 failed, after `hopdiag-ng/sim` was checked out. An earlier run timed out on `#pd` because `demo_worlds` was absent. That absence was the sparse checkout, not a page defect.
- `tools/test_gui_browser.py`: passed, including `Apply state: confirmed`, when the app process was Python 3.12.
- `tools/test_extracted_gui_package.py`: passed, 2293 authenticated files, same interpreter condition.
- `hopdiag-ng/host/tests/test_app_gui.py`: `FAILURES: 0` on Python 3.12 with Playwright, after the historical XN297 dump fixture was checked out. The first run timed out on that import because the fixture was outside the sparse checkout.
- p51-v13 scheduler, option logging, decide, host harness (43), and `verify_stage1` through `verify_stage4`.

Not a pass:

- `hopdiag-usb-audit/run_all.sh` and the ELF `nm` tests were not run. `GCC_BIN` and `BOARD` are unset. The combined script treats that skip as a failure. This sandbox does not. It is not a firmware pass and not a reference-hash pass.
- `p51-v13/verify_stage6.py` exited because `/tmp/DIY-Multiprotocol-TX-Module` is not present. The repo was not cloned.
- `tools/build_review_packages.py --check` is expected to match on the following commit, which updates only `review-packages/*/MANIFEST.json` and does not change `hopdiag-ng/hosted` or `contracts`. `built_from_commit` in those manifests is the parent of that commit. The check compares file hashes, not that field. Regenerating the manifest is not a new review. An earlier check failed after this handoff was saved inside `hopdiag-ng/hosted`, because that directory is one of the hashed trees.
- Docker is not installed here. `compose-smoke.sh` was not executed on this machine.

## Negative coverage that now runs inside `test_hosted_api.py`

Foreign `Host` is 421 and the page does not return the token. Negative and non-numeric `Content-Length` are 400. A 100000-deep JSON array is 400. `/api/state` has no `root`. Export leaves no `hosted-export-*` directory. `EXPORT_MAX = 10` is 413. A leased job with an expired lease and `recover_count` 2 becomes `failed` with `not a successful analysis`, and a later enqueue is accepted. A missing blob fails that job. The following job reaches `succeeded` with `result.ok` true. Every `/ux/` URL referenced by the page is 200. Traversal, `guide.html`, and a `.py` name are 404. The page contains the 1200 baud refusal. `deploy.sh` is non-zero. Postgres stays on the overlay.

## Remaining limitations

SIGKILL during archive or restore publication is process termination, not power loss. The HS256 simulator is not Entra or Supabase. MCP `initialize` / `tools/list` / `tools/call` was not attached to OpenHands, Claude, or Codex. No physical serial device was opened. No RF command was sent. The HTTP API still does not use `PostgresStore`. Local Python 3.10 cannot import `p51ctl_model.py`. Firmware `run_all.sh` was not run.

Please review. I will not merge PR #6.
