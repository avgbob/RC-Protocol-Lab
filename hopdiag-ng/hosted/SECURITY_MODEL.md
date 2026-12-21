# Security model

The hosted lab is read-only toward instruments. It does not open a serial port, flash firmware, or send an RF command. Authorization to analyze a file is not authorization to transmit.

## Accounts

`HOSTED_AUTH=local` is the deployment default.

| Role | Can do | Cannot do |
| --- | --- | --- |
| administrator | accounts, audit, export, all evidence, analysis | serial, firmware, RF |
| researcher | read evidence, run approved analysis, hypotheses, experiments, reports | create accounts, export the whole store, serial |
| contributor | submit and read their own evidence, queue analysis of their own evidence | other people's evidence, export, audit, hypotheses, experiments, serial |

Passwords are stored as scrypt hashes. The password is not written to the audit log and is not put in the HTML.

Sessions are random secrets. The database stores only SHA-256 of the secret. The browser gets an `HttpOnly` `SameSite=Strict` cookie. Cookie writes also require `X-CSRF-Token`. A bearer token is returned only when the client sends `X-Return-Token: 1`, for non-browser tools.

Eight failed sign-ins per username and client address in five minutes return 429. The limiter is per API process.

Evidence submission and job creation still require the exact sentence `I authorize analysis of this capture`.

A contributor cannot call `record_hypothesis` or `propose_experiment` on `/api/agent/invoke` or `/api/mcp`. A researcher or administrator can. The stored author is the authenticated account id and username. A name sent in the request is kept as `described_as` or `described_contributor` and is not attribution.

Job completion is accepted only from the attempt id issued at claim. A worker whose lease expired cannot heartbeat, finish, or overwrite a later attempt or a terminal state. A cancelled job whose worker disappeared is marked cancelled. It is not left queued, because a queued cancelled job cannot be claimed and would hold a queue slot. The API process does not claim jobs and does not run the analyzer. With `--no-worker`, the analyze route returns 504 and leaves the job queued.

`HOSTED_AUTH=entra` and `HOSTED_AUTH=supabase` still refuse to start unless `HOSTED_IDENTITY_SIMULATION=1` and `HOSTED_IDENTITY_ISSUER`, `HOSTED_IDENTITY_AUDIENCE`, and `HOSTED_IDENTITY_SECRET` are all set. The result is an HS256 check of `iss`, `aud`, `exp`, `nbf`, and a `role` of `admin`, `researcher`, or `contributor`. It does not call Microsoft or Supabase. A cookie is not accepted in that mode. Login is disabled. The bearer subject is the evidence owner and the audit actor. An unknown role, the wrong issuer, the wrong audience, or an expired token is rejected. The shared development token is not enabled as a fallback.

`GET /api/admin/diagnostics` is administrator-only. It reports queue counts, store bytes, a capacity warning above 80 percent of the cap, the worker heartbeat file, and `backup-status.json` when those files exist. Structured logs are JSON lines on stderr. Passwords and tokens are not fields.

External agents use the same roles. A contributor cannot record a hypothesis or propose an experiment. No agent tool deletes original evidence or sends a hardware command. See `MCP_INTERFACE_PROPOSAL.md`. The default bind remains loopback, and `HOSTED_ALLOWED_HOSTS` was not widened.

Restore does not extract a tar into the destination. Absolute names, `..`, symlinks, hard links, and device members are rejected. An existing store is not overwritten.

## What is not a public deployment

`HOSTED_AUTH=dev-token` embeds a shared token and accepts `X-HDNG-Token`. The process refuses to bind anything except loopback in that mode. Do not publish that mode.

Selecting `entra` or `supabase` exits before listen unless the HS256 simulation variables above are set. There is no silent fallback to the shared token. No Microsoft tenant and no Supabase project was configured.

## Secrets

Compose reads `HOSTED_BOOTSTRAP_PASSWORD` from the environment. `.env` is not committed. The one-time generated password, if the operator does not set one, is printed once on the server's stdout at first boot. It is not written into the page.

## Request boundary

`Host` must be `localhost`, `127.0.0.1`, or `::1` unless `HOSTED_ALLOWED_HOSTS` names more. Any other host, including a DNS-rebinding name pointed at loopback, gets 421 on every path. The public name `lab.strugglebussolutions.org` is not on that list.

`Content-Length` must be a non-negative integer. A negative or non-numeric value is 400 and the body is not read. JSON nested more than 32 levels is 400. The shared development token, when that mode is on, is compared with `hmac.compare_digest`.

`/api/state` does not return the storage path.

Export is limited by `HOSTED_EXPORT_MAX_BYTES` (512 MiB) and by the process `EXPORT_MAX`, whichever is smaller. A larger store is 413. The temporary export directory is removed after the response is built, including when the cap refuses the export.

`/ux/` serves only the design-system `.css` and `.js` files next to the page, by the same whitelist as the localhost app. Traversal and other suffixes are 404. The Host allowlist applies to those files too.

The page shows control `Apply state` from the record (`requested`, `acknowledged`, `confirmed`, `refused`, or `unknown`) and its basis. Confirmed means a STATUS readback. The hosted service does not invent that state and does not send the control protocol.

## Three modes

The same engines, evidence formats, and experiment definitions run in three ways. None of the essential research functions require the internet, a cloud account, a hosted database, or an AI subscription.

| Mode | What it is | What it does not need |
| --- | --- | --- |
| Offline standalone | `hdng_app.py` on this computer. `__HOSTED__` is 0. | network, Docker, an account provider |
| Self-hosted Docker | Compose on loopback, local accounts, SQLite. | a public DNS name, a cloud database |
| Optional cloud or AI | Simulated identity only, until a real provider is chosen. Agent tools are local and read-only toward hardware. | not required for analysis or evidence |

Web Serial refuses 1200 baud before the browser requests or opens a port. That rate is the Maple reset-to-bootloader signal. The page still does not write. Closing a port that was opened at another baud can still drop DTR.

## Limits

Request `Content-Length` and decoded capture size are both capped. The store has a byte cap. The queue has a cap. Export deletes its temporary directory after the response is built.
