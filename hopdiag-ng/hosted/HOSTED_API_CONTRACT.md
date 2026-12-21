# Hosted API contract

Base: the process from `hopdiag-ng/hosted/server.py`.

Deployment auth is local (`POST /api/login`, cookie or `Authorization: Bearer`, `X-CSRF-Token` on cookie writes). `GET /api/health` and `GET /api/ready` need no account. The shared `X-HDNG-Token` header exists only when the process was started in loopback `dev-token` mode, which the tests use. It is refused on any other bind.

Authorization sentence, when required: `I authorize analysis of this capture`.

A failed analyzer is `status: failed` and `result.ok: false` even if `result.report` is present and even if a retain-one analyzer exited 0. HTTP 200 on `GET /api/jobs/{id}` means the job record was returned, not that analysis succeeded. The synchronous log route `POST /api/hopdiag-log/analyze` still uses HTTP 422 when `ok` is false, matching the localhost page.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/api/health` | No account. `commands_enabled: false`. |
| GET | `/api/ready` | No account. Store ping and writable blob directory. |
| POST | `/api/login` | Local accounts only. Sets `lab_session`. |
| POST | `/api/accounts` | Administrator. |
| GET | `/api/audit` | Administrator. |
| GET | `/` | Same `ui.html`, `__HOSTED__` = 1. Local mode embeds no token. |
| GET | `/api/state` | Small hosted state so the page can route. |
| GET | `/api/hopdiag-log/compatibility` | Existing analyzer inventory. `deployment` is `hosted-python`. `default_build` is null. |
| GET | `/api/sim-fixture` | One-trial fixture bytes. `evidence_class` is `fixture`. |
| POST | `/api/evidence` | Original bytes, filename, transport, class label, clocks, optional `declared_sha256`. Confirmation required. |
| POST | `/api/jobs` | `{evidence_id, confirm}`. Returns 202 `queued`. |
| GET | `/api/jobs/{id}` | `queued`, `running`, `succeeded`, `failed`, or `cancelled`. |
| POST | `/api/jobs/{id}/cancel` | Queued work is cancelled. A running analyzer is killed when the cancel flag is seen. |
| POST | `/api/hopdiag-log/analyze` | Same body as the localhost page. Admits the bytes into the evidence store and queues one job. The request then waits for a worker. It does not claim the job and it does not call the analyzer, including when the process was started with `--no-worker`. HTTP 200 when the worker reports `ok: true`. HTTP 422 when the worker reports failure or cancellation. HTTP 504 when the job is still unfinished at the timeout; the job stays queued and the original bytes remain stored. 507 when the store is full. 429 when the queue is full. It does not write `hopdiag-log-originals`. |
| GET | `/api/agent/tools` | Allowlist. |
| POST | `/api/agent/invoke` | `{tool, arguments, confirm}`. |
| GET | `/api/export` | Zip of `manifest.json` and `blobs/<sha256>`. |
| GET | `/api/admin/diagnostics` | Administrator. SQLite queue counts, byte cap, capacity warning, heartbeat file, backup status. `commands_enabled` is false. |
| POST | `/api/mcp` | JSON-RPC `initialize`, `tools/list`, `tools/call`. Authenticated. `protocolVersion` is `2024-11-05`. Not a third-party client session. |

`HOSTED_AUTH=entra` or `supabase` listens only in the explicit HS256 simulation described in `SECURITY_MODEL.md`. Health then reports `auth: external`. That string means the simulator, not the named provider. `POST /api/login` is 404 in that mode.

Setting `HOSTED_DATABASE_URL` prevents the process from listening. The ready payload's `store` field remains `sqlite` for a process that did start.

Limits: `HOSTED_MAX_BYTES` (default 32 MiB) returns 413. `HOSTED_MAX_STORE_BYTES` (default 512 MiB) returns 507. `HOSTED_QUEUE_LIMIT` (default 8) and `HOSTED_MAX_RUNNING` (default 2) return 429. Analyzer timeout defaults to 180 seconds. The server process reads those variables. A client-supplied contributor name is descriptive metadata. The stored owner is the authenticated account.

`evidence_class` is an operator label (`class_is_operator_label`). The server does not promote it to verified historical evidence.

H records: `*HH` must end the record. Extra bytes are rejected before a build is trusted. See GitHub issue 4.
