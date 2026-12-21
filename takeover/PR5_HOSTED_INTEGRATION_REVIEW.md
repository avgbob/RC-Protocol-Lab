# PR #5 (Grok, hosted read-only Protocol Lab): integration review (2026-12-21)

| | |
|---|---|
| Source | `grok/hosted-protocol-lab` @ `55f414f9d0f5acd5e87f6c5315f8f33cfd2efb41`, 5 commits on top of takeover `884eee8` |
| Integrated | into `claude/unified-protocol-lab-takeover` by a merge commit (Grok's history kept), then one fix commit |
| Merge result | no textual conflicts with the takeover changes after `884eee8` (USBCTL2 handoff, DTR work, experimental c3x) |
| Not in scope | `main` is untouched; the service is **not deployed**; this is not USBCTL2 acceptance |

## What was reviewed

The full code was read rather than the handoff alone:

- `server.py`, `store.py`, `jobs.py`, `worker.py`, `agent.py`, `transport.py`;
- the Acquire view and Web Serial code in `ui.html`;
- the analyzer changes;
- the Dockerfile and compose file;
- the tests.

## Defects found and fixed (negative regression tests in `tests/test_hosted_api.py`, "integration review" block)

| # | Defect | Severity | Fix | Test |
|---|---|---|---|---|
| H1 | **DNS rebinding.** `GET /` embeds the token and answers any `Host`. A hostile web page can re-point its own name at 127.0.0.1, read `/`, take the token and drive the API from the victim's browser, even with the loopback-only bind. | high (local attacker via browser) | `Host` allowlist (loopback names by default; `--allowed-hosts` / `HOSTED_ALLOWED_HOSTS`); anything else gets 421 on every path | foreign `Host` → 421 on `/` and `/api/*`; `localhost:port` served |
| H2 | Negative `Content-Length` → `rfile.read(-1)` reads until the client closes: unbounded memory | high (DoS) | rejected with 400 | `-1` → 400 |
| H3 | Non-numeric `Content-Length` and deeply nested JSON → 500 with an exception text | low | 400 | both → 400 |
| H4 | `GET /api/export` leaves a `hosted-export-*` directory per request, never removed; no size bound | medium (disk) | `TemporaryDirectory`; export refused with 413 above `HOSTED_EXPORT_MAX_BYTES` (512 MiB default) | 3 exports leave nothing; over-limit → 413 |
| H5 | A job left `running` by a dead or restarted worker never finishes and holds a run slot and a queue slot for ever (eventually the API answers 429 permanently) | medium | `Store.recover_stale()` at worker start and every 30 s: fails jobs running longer than 2× the analyzer timeout, with the reason | stale job → `failed`, "worker stopped…" |
| H6 | Any exception other than `AnalyzeError` in a job (e.g. missing blob, database error) escapes `run_job` and **kills the worker thread or process**, leaving the job `running` | medium | the job fails with the exception named; the worker continues | missing blob → job `failed` (`FileNotFoundError`), drain continues |
| H7 | Blob temporary file had a fixed name (`<sha>.tmp`). The API and the worker are separate processes on one volume (compose), so concurrent writers can interleave; there was no fsync | low | unique temporary name, fsync before rename | no `*.tmp` left |
| H8 | Web Serial baud is a free field. 1200 baud is the Maple reset-to-bootloader signal: opening and closing at 1200 resets a MULTI module | medium (operator safety) | 1200 refused before opening | static check of `ui.html` |
| H9 | `/api/state` disclosed the server's storage path | low | removed | checked |
| H10 | Token comparison not constant-time | low | `hmac.compare_digest` | (covered by the 403 test) |
| H11 | `test_hosted_api.py` assumed Docker is absent; with the Docker client installed, `deploy.sh` correctly stops at the missing `.env` and the test failed | test defect | the test accepts both environments | |

## Reviewed and kept as is

**H-record checksum rule (Grok, issue #4).** An H record must end at `*HH`. Only CR/LF is removed; a trailing space or
extra bytes fail. Historical evidence: all 69 checksummed H records in the 7 committed capture files end exactly at
`*HH`. None is affected, so the stricter rule stays. The tests cover:

- `*3E junk`;
- a trailing space;
- a CRLF line in an LF file;
- conflicting H builds.

**Authorization.** The exact phrase is required on all four write paths:

- `POST /api/evidence`;
- `POST /api/jobs`;
- `POST /api/hopdiag-log/analyze` (enforced inside `analyze_capture`);
- the agent's `analyze_evidence`.

There is no serial, RF or firmware path: the agent refuses serial tools, and the hosted code constructs no serial port.

**Web Serial.**

- Read-only: no writer, no `write`, no `setSignals`.
- Bytes are stored as received, with IndexedDB recovery.
- Browser timestamps are labelled as not RF timestamps.
- Opening a port asserts DTR (Web Serial default), which is a normal USB connection for USBCTL2 and c3x.
- Browser serial permission is not control authorization; the hosted service has no control path.

**CSRF.** The API requires the custom `X-HDNG-Token` header and sends no CORS headers, so a cross-origin page cannot send it.

**Deployment config.**

- Loopback port binding (`127.0.0.1:8088`).
- Non-root user in the image.
- The `postgres` service is a schema placeholder: the running store is SQLite.

## Test results on the integrated tree (Linux)

| Suite | Result |
|---|---|
| `test_hopdiag_log_analyze` | PASSED |
| `test_hopdiag_log_differential` | PASSED |
| `test_hopdiag_log_browser` | PASSED |
| `test_hosted_api` | PASSED (43 checks incl. the review block) |
| `test_hosted_browser` | PASSED |
| `takeover/run_combined_regression.sh` (now includes the hosted suites, `dtr_race`, `reconnect_latch_c3x`) | see CURRENT_HANDOFF |

**Docker in an isolated workspace:**

- The Docker daemon could be started.
- `docker compose config` parses, and publishes only on `127.0.0.1`.
- **The image was not built**: the base image registry (`registry-1.docker.io`) is not reachable from this workspace.
- No container was started.

## Implemented vs unverified

| Area | State |
|---|---|
| Hosted API, evidence store, jobs, cancel, export, agent tools | implemented; tested in-process and with a separate worker process (SQLite) |
| Docker image build and container startup | **unverified** (registry unreachable here) |
| PostgreSQL / Supabase | schema only; **not run** |
| Web Serial with a real device; permissions across browsers; disconnect recovery on hardware | **unverified** (headless Chrome, no device) |
| Production security | **not provided**. One shared static token handed to whoever can load `/`, no user accounts, no TLS, no per-user isolation, no audit log, no rate limiting, no request timeouts. Loopback, single operator only. **Do not expose to a LAN or the internet** without a separate security design. |
| SQLite across two processes | default 5 s busy timeout; the cross-process `max_running` check can overshoot by one under a race. Acceptable for one operator; not for multi-user |
| Export | built in memory and on disk, capped at 512 MiB |
