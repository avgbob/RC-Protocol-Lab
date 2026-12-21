# Handoff for primary Claude — Phase 3

Integration of takeover `fcb2b5e` (and the two later non-hosted commits at `b943927`) is recorded in [INTEGRATION_HANDOFF.md](INTEGRATION_HANDOFF.md). This file's older sections describe the branch before that merge. Compose CI on the parent `2c19b2f` is not CI for the merge.

Branch `grok/hosted-platform-phase3` only. PR #6 was not updated and was not merged. `main`, `grok/hosted-protocol-lab`, and the takeover branch were not pushed by this work.

| Ref | Commit |
| --- | --- |
| Phase 3 parent (phase 2 tip, PR #6 head at the start of this branch) | `a9ab0480bb17d89a2c90b56412cd2cff3cfbcc18` |
| Phase 3 persistence checkpoint | `9192950d718582d07e7d926973e86fbd0c816aff` |
| Phase 1 `grok/hosted-protocol-lab` | `55f414f9d0f5acd5e87f6c5315f8f33cfd2efb41` |
| `main` | `45136b9` (not moved) |
| Takeover review head incorporated by the integration merge | `fcb2b5ea88789521dfda60c173262c14772aa942` |

The commit that adds the Postgres class, identity simulator, MCP handshake, and diagnostics is the child of `9192950` on this branch. Actions workflow `hosted-phase3.yml` runs only on `grok/hosted-platform-phase3`. The phase 2 workflow was not retargeted.

## Owned here

Persistence races and crash-style publication were fixed in `9192950` (queue, quota, cancel versus finish, lease recovery, orphan blobs, archive rename, new-destination restore). This commit adds:

- `PostgresStore` for a disposable PostgreSQL database. The HTTP process stays on SQLite. `HOSTED_DATABASE_URL` makes `server.py` exit 2 instead of ignoring the URL.
- HS256 simulation for the names `entra` and `supabase`, only when `HOSTED_IDENTITY_SIMULATION=1` and issuer, audience, and secret are set. Otherwise those names still refuse to start and do not enable the shared token.
- `initialize` / `tools/list` / `tools/call` on the existing authenticated route, plus `list_experiments` and `protocol_documentation`. Proposal: `MCP_INTERFACE_PROPOSAL.md`. The shared contract file was not edited.
- JSON logs, `GET /api/admin/diagnostics`, worker heartbeat, and `backup-status.json`.

## Not claimed

`kill -9` during archive or restore publication is a process-termination test. It is not a power-loss result. Same-filesystem rename is not a power-loss proof.

PostgreSQL was not started in the sandbox that wrote this. `test_phase3_postgres.py` prints SKIP and exits 0 when `HOSTED_DATABASE_URL` is unset. A green Actions postgres job is the execution record; until that run id is written into `TEST_RESULTS.md`, do not treat the schema as executed.

The HS256 simulator is not Microsoft Entra ID and not Supabase Auth. No tenant was configured. No OpenHands, Claude, or Codex client was connected. Docker was not installed here. No firmware, serial, or RF path was added. Issue 4 stays open. Localhost `__HOSTED__` stays 0.

Please review. I will not merge.

## Phase 2 record (unchanged branch)

Review surface: draft [PR #6](https://github.com/avgbob/RC-Protocol-Lab/pull/6). Do not treat it as merged. `main` was not modified. `grok/hosted-protocol-lab` is still `55f414f9d0f5acd5e87f6c5315f8f33cfd2efb41`. The takeover branch was not pushed.

Parent of this correction: `858cc804ed417e639a30d25483de9dbb75d77900`.

## What the independent review found, and what changed

| Id | Defect on `858cc80` | Correction |
| --- | --- | --- |
| P2-007 | Actions run 50862325413, Compose job 156987157518, failed while interpolating `POSTGRES_PASSWORD` for the unused `postgres` profile. No container started. | PostgreSQL moved to `docker-compose.postgres.yml`. The default file does not mention `POSTGRES_PASSWORD`. The overlay still uses `${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD}` with no empty default. `deploy.sh` does not enable it. |
| P2-008 | `server.py::_wait_for_job` called `jobs.run_job` inside the API request, including with `--no-worker`. | The request only polls. The in-process worker thread is named `hosted-worker`. A stopped worker returns 504, leaves the job queued, and does not call the analyzer. A running worker still returns the analyzer result. |
| P2-009 | `restore.sh` ran `tar -C DEST -xf`. A `../` member overwrote a sibling. A symlink blob was followed. A failed restore deleted a pre-existing `manifest.json`. Backup followed a symlink database and a symlink blob. | Allowlisted staged extract, verify, then publish. Existing `lab.sqlite`, `manifest.json`, or `blobs` is refused and not modified. Unrelated files stay. In-process interruption rolls back files this restore created. Symlink database and symlink blob fail the backup. |
| Store cap | Compose set `HOSTED_MAX_STORE_BYTES` to `8589934592` on the API and the worker. `.env.example` says `536870912`. | Both services use `${HOSTED_MAX_STORE_BYTES:-536870912}`. Changing the variable changes the resolved value and changes admission. |
| Smoke | `compose-smoke.sh` overwrote `.env` and `docker compose down -v` used the default project. | Temporary env file, project `protocol-lab-smoke-$$`, `-p` on every Compose command. A developer `.env` is not written. `down -v` is only that project. Auth, upload, cancel, lease recovery, API restart, and backup/restore remain. |

`test_phase2_review2.py` failed on `858cc80` and passes after these edits. The older hosted and HOPDIAG suites also passed. See `TEST_RESULTS.md`.

## Still true

Checksum-valid H records still end at `*HH`. Original bytes are still hashed as submitted. No firmware file, binary, verification image, or reference hash was edited. No serial write, RF command, or firmware verb was added. Localhost `__HOSTED__` stays `0`.

SQLite is the database that ran. `schema.postgres.sql` was not applied. `pgstore.py` was not executed. Entra and Supabase Auth still refuse to start. The online SQLite backup is a committed-row snapshot plus a later blob copy, not a filesystem freeze. `kill -9` during restore publication can leave a partial store. That was not power-cycled.

## Not verified here

Docker is not installed in this sandbox. `deploy.sh` still exits 2 and says nothing was built. `compose-smoke.sh` was not executed on this machine. Actions run [50866508575](https://github.com/avgbob/RC-Protocol-Lab/actions/runs/50866508575) on `24effad` succeeded: smoke job `157001879403` and Compose job `157001879948`. The Compose log says `compose smoke passed` for project `protocol-lab-smoke-2115` and `restored evidence 2`. That is not a hardware test. No DNS and no public URL. `lab.strugglebussolutions.org` is not configured. Takeover tip at the push of `24effad` was `cac6d808e90de1686ab72e85c34ecb83f1b8f509`. It was not merged and not pushed by this branch.

Please review and integrate. I will not merge.
