# Hosted API contract

Base: the process from `hopdiag-ng/hosted/server.py`. Header `X-HDNG-Token` on every `/api/` route except `GET /api/health`.

Authorization sentence, when required: `I authorize analysis of this capture`.

A failed analyzer is `status: failed` and `result.ok: false` even if `result.report` is present and even if a retain-one analyzer exited 0. HTTP 200 on `GET /api/jobs/{id}` means the job record was returned, not that analysis succeeded. The synchronous log route `POST /api/hopdiag-log/analyze` still uses HTTP 422 when `ok` is false, matching the localhost page.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/api/health` | No token. `commands_enabled: false`. |
| GET | `/` | Same `ui.html`, `__HOSTED__` = 1. |
| GET | `/api/state` | Small hosted state so the page can route. |
| GET | `/api/hopdiag-log/compatibility` | Existing analyzer inventory. `deployment` is `hosted-python`. `default_build` is null. |
| GET | `/api/sim-fixture` | One-trial fixture bytes. `evidence_class` is `fixture`. |
| POST | `/api/evidence` | Original bytes, filename, transport, class label, clocks, optional `declared_sha256`. Confirmation required. |
| POST | `/api/jobs` | `{evidence_id, confirm}`. Returns 202 `queued`. |
| GET | `/api/jobs/{id}` | `queued`, `running`, `succeeded`, `failed`, or `cancelled`. |
| POST | `/api/jobs/{id}/cancel` | Queued work is cancelled. A running analyzer is killed when the cancel flag is seen. |
| POST | `/api/hopdiag-log/analyze` | Same body as the localhost page. Synchronous. Stores the bytes. |
| GET | `/api/agent/tools` | Allowlist. |
| POST | `/api/agent/invoke` | `{tool, arguments, confirm}`. |
| GET | `/api/export` | Zip of `manifest.json` and `blobs/<sha256>`. |

Limits: `HOSTED_MAX_BYTES` (default 32 MiB) returns 413. More than 8 queued or running jobs returns 429. Analyzer timeout defaults to 180 seconds.

`evidence_class` is an operator label (`class_is_operator_label`). The server does not promote it to verified historical evidence.

H records: `*HH` must end the record. Extra bytes are rejected before a build is trusted. See GitHub issue 4.
