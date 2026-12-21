# Test results

## Integration merge

Local sandbox notes are below. Docker was not installed here. The Compose and PostgreSQL execution record for the merged tree is Actions run [50879160800](https://github.com/avgbob/RC-Protocol-Lab/actions/runs/50879160800) on `9af4726150b9be05f7b091afdf2638fba1d685d1`: unit `157045963860`, compose `157045962902`, postgres `157045962306`, all success. That run is not a hardware test.

See [INTEGRATION_HANDOFF.md](INTEGRATION_HANDOFF.md). PostgreSQL was not contacted on this machine. No serial device was opened. No RF or firmware command was sent.

`test_hosted_api.py` passed on CPython 3.12.15, including the ported takeover negative block (deep JSON 400, export 413, stale lease failure, next job after a failed job, `/ux/` whitelist, separate Postgres overlay). `test_phase3_postgres.py` printed SKIP and exited 0 because `HOSTED_DATABASE_URL` was unset. That is not a PostgreSQL pass.

`test_control_state.py` and `test_p51ctl_link.py` passed on 3.12.15. They do not import on 3.10.22: `p51ctl_model.py` line 115 is a nested f-string. The file was not edited.

`tools/ux/test_ux_workflows.py` passed 53 checks after `hopdiag-ng/sim` was present. `tools/test_gui_browser.py` passed, including `Apply state: confirmed`, when the app process was 3.12. `tools/test_extracted_gui_package.py` passed (2293 files). `hopdiag-ng/host/tests/test_app_gui.py` finished with `FAILURES: 0` on Python 3.12 with Playwright. `node hopdiag-ng/app/ux/tests/test_guidance_units.js` passed 18 tests.

Not run: `hopdiag-usb-audit/run_all.sh` (`GCC_BIN` and `BOARD` unset). `verify_stage6.py` (external multiprotocol checkout absent). `compose-smoke.sh` (no Docker). `tools/build_review_packages.py --check` matches after the manifest-only commit that follows the hosted text. That commit does not change `hopdiag-ng/hosted` or `contracts`.

Parent Actions run [50874954001](https://github.com/avgbob/RC-Protocol-Lab/actions/runs/50874954001) on `2c19b2f` succeeded: compose job `157031313157`, postgres job `157031313605`, unit job `157031313676`. That run is not this merge.

## Phase 3, local sandbox, after `9192950`

Docker was not installed. PostgreSQL was not installed. No serial device was opened. No RF or firmware command was sent. No Entra tenant, Supabase project, OpenHands session, Claude session, or Codex session was opened.

| Command | Result |
| --- | --- |
| `python3 hopdiag-ng/hosted/tests/test_phase3_concurrency.py` | PASSED. Reproduced before the `9192950` fix; passes after. |
| `python3 hopdiag-ng/hosted/tests/test_phase3_backup.py` | PASSED. SIGKILL is process termination, not power loss. |
| `python3 hopdiag-ng/hosted/tests/test_phase3_postgres.py` | SKIP. `HOSTED_DATABASE_URL` unset. Exit 0. This is not a PostgreSQL pass. |
| `python3 hopdiag-ng/hosted/tests/test_phase3_identity.py` | PASSED. Simulated HS256 only. |
| `python3 hopdiag-ng/hosted/tests/test_phase3_mcp.py` | PASSED. Loopback JSON-RPC only. |
| `python3 hopdiag-ng/hosted/tests/test_phase3_ops.py` | PASSED. |
| `python3 hopdiag-ng/hosted/tests/test_phase2.py` | PASSED. |
| `python3 hopdiag-ng/hosted/tests/test_phase2_review.py` | PASSED. |
| `python3 hopdiag-ng/hosted/tests/test_phase2_review2.py` | PASSED. |
| `python3 hopdiag-ng/hosted/tests/test_hosted_api.py` | PASSED. `deploy.sh` still exits non-zero and says nothing was built or started. |

Actions run [50871933988](https://github.com/avgbob/RC-Protocol-Lab/actions/runs/50871933988) on `bfa191e`: unit job `157020795362` passed and Compose job `157020795861` passed. Postgres job `157020795848` stayed inside `test_phase3_postgres.py`. A read left the connection in a transaction, the next `transaction()` block was only a savepoint, and the second connection waited on `pg_advisory_xact_lock`. The run was cancelled. That is not a PostgreSQL pass.

Actions run [50874574489](https://github.com/avgbob/RC-Protocol-Lab/actions/runs/50874574489) on `ea54f79`: unit job `157029966583` passed and Compose job `157029966767` passed. Postgres job `157029966765` failed in `export_portable` with `sqlite3.OperationalError: 11 values for 12 columns`. The behavioral checks before the export had passed, including two connections, claim, cancel, and lease recovery. The insert placeholder is corrected in the following commit. That failure is not a PostgreSQL pass. The autocommit change is what stopped the hang. `lock_timeout` is 5s.

## Phase 2 record

Sandbox, after the P2-007..P2-009 corrections on parent `858cc804ed417e639a30d25483de9dbb75d77900`. Docker was not installed (`NO_DOCKER`). No container was built or started here. No serial device was opened. No RF or firmware command was sent. Playwright Chromium was launched for the browser tests. PostgreSQL was not started.

On `858cc80`, before these edits, `python3 hopdiag-ng/hosted/tests/test_phase2_review2.py` exited 1. The failures were: the default Compose file still interpolated `POSTGRES_PASSWORD`, `HOSTED_MAX_STORE_BYTES` stayed the literal `8589934592`, `compose-smoke.sh` wrote `.env` and ran `down -v` without a project name, `_wait_for_job` called `jobs.run_job`, restore followed a path-traversal member and a symlink blob, and backup followed a symlink `lab.sqlite`. Admission of the same bytes at two store caps already behaved, and a concurrent backup already verified or failed closed. Those two checks passed on the old commit as well.

GitHub Actions run [50862325413](https://github.com/avgbob/RC-Protocol-Lab/actions/runs/50862325413) on `858cc80`: smoke job succeeded, Compose job `156987157518` failed with `error while interpolating services.postgres.environment.POSTGRES_PASSWORD: required variable POSTGRES_PASSWORD is missing a value`. No container from that job started.

| Command | Result |
| --- | --- |
| `python3 hopdiag-ng/hosted/tests/test_phase2_review2.py` | FAILED on `858cc80`. PASSED after the corrections. |
| `python3 hopdiag-ng/hosted/tests/test_phase2_review.py` | PASSED. |
| `python3 hopdiag-ng/hosted/tests/test_phase2.py` | PASSED. |
| `python3 hopdiag-ng/hosted/tests/test_hosted_api.py` | PASSED, including `deploy.sh` exit non-zero and the text that nothing was built or started. |
| `python3 hopdiag-ng/hosted/tests/test_hosted_serial.py` | PASSED. Fake Web Serial only. |
| `python3 hopdiag-ng/hosted/tests/test_hosted_browser.py` | PASSED. Simulated instrument, not Web Serial hardware. |
| `python3 hopdiag-ng/host/tests/test_hopdiag_log_analyze.py` | PASSED. |
| `python3 hopdiag-ng/host/tests/test_hopdiag_log_browser.py` | PASSED. |
| `python3 hopdiag-ng/host/tests/test_hopdiag_log_differential.py` | PASSED. |

Not run here: `docker build`, `docker compose up`, `compose-smoke.sh` on this machine, PostgreSQL DDL, Supabase, Entra, a physical Web Serial device. Docker is absent in this sandbox.

GitHub Actions run [50866508575](https://github.com/avgbob/RC-Protocol-Lab/actions/runs/50866508575) on `24effad0e3ec3411d45f640fa415bbe445760f5c` succeeded. Smoke job `157001879403` passed. Compose job `157001879948` passed. The log shows project `protocol-lab-smoke-2115`, `compose smoke passed`, and `restored evidence 2`. That run is a loopback container test, not a hardware test or a public deploy.
