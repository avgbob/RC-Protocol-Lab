# Known limitations

- Actions run 50879160800 executed the merged tree at `9af4726`. A later commit that only rewrites review-package manifests does not change hosted behavior. SIGKILL during archive or restore is still not power loss.
- `p51ctl_model.py` uses a Python 3.12 f-string. Python 3.10 cannot import it. The model and the firmware were not edited to hide that.
- `server.py` exits if `HOSTED_DATABASE_URL` is set. The HTTP API does not speak PostgreSQL. `PostgresStore` covers evidence, quota, and jobs, not accounts, sessions, or audit. A sandbox run that skips `test_phase3_postgres.py` did not execute the DDL.
- HS256 simulation is not Microsoft Entra ID and not Supabase Auth. It starts only when `HOSTED_IDENTITY_SIMULATION=1` and the issuer, audience, and secret are set. There is no JWKS and no RS256.
- `POST /api/mcp` speaks a JSON-RPC subset (`initialize`, `tools/list`, `tools/call`) on the authenticated HTTP route. It was not connected to OpenHands, Claude, or Codex. It is not a stdio server.
- `kill -9` around archive publish and new-destination restore was tested. Power loss was not. A same-filesystem `rename` is not a power-loss proof. A crash after the blob rename and before the SQLite commit can leave an unreferenced file until the next `Store()` open, which deletes it. The file is not removed inside rollback, because another process may already have deduplicated onto it.
- Restore onto a destination that already has unrelated files and no store markers is still the in-place publish from P2-009. New destinations publish by rename.
- The admin diagnostics route reads SQLite counters in this process. It is not a Postgres dashboard. The rate limit is still per API process.
- Browser Web Serial tests replace `Navigator.prototype.serial`. They do not open a USB device. The page refuses 1200 baud before opening. Close can still drop DTR.
- Docker Compose publishes loopback only. It is not a public deployment.

## Earlier notes

- Local accounts are a single-process password store. They are not Entra ID and not Supabase Auth.
- The rate limit is in memory in the API process. A second API process has its own window.
- SQLite remains the database the HTTP API executes. A crash between `BEGIN IMMEDIATE` and commit is left to SQLite's WAL recovery, which was not power-cycled.
- A worker lease is time-based. A live worker that stops heartbeats is treated as abandoned.
- Export holds the store lock while it reads blobs. A very large store can stall other requests. There is no streaming export.
- `compose-smoke.sh` was not run in this sandbox because Docker is absent. Actions run 50862325413 failed before startup. Actions run 50866508575 on `24effad` passed the smoke job and the Compose job. Actions run 50866728857 on `a9ab048` also passed. That is still not a public deploy.
- `POST /api/hopdiag-log/analyze` waits up to the analyzer timeout. With no worker it returns 504 and leaves the job queued. It does not run the analyzer in the API process.
- Docker Compose publishes `127.0.0.1:8088` only. It is not a public deployment of `lab.strugglebussolutions.org`.
- The review ZIP was not rebuilt.

