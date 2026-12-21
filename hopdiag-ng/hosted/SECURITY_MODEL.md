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

Job completion is accepted only from the attempt id issued at claim. A worker whose lease expired cannot heartbeat, finish, or overwrite a later attempt or a terminal state. A cancelled job whose worker disappeared is marked cancelled. It is not left queued, because a queued cancelled job cannot be claimed and would hold a queue slot.

The API process does not claim jobs and does not run the analyzer. `POST /api/hopdiag-log/analyze` queues work and waits. With `--no-worker`, or with the worker container stopped, that wait ends in HTTP 504 and the job stays queued. Analysis runs only in the worker thread or the worker process.

Restore does not extract a tar into the destination. Absolute names, `..`, symlinks, hard links, and device members are rejected. An existing store is not overwritten.

## What is not a public deployment

`HOSTED_AUTH=dev-token` embeds a shared token and accepts `X-HDNG-Token`. The process refuses to bind anything except loopback in that mode. Do not publish that mode.

Selecting `entra` or `supabase` exits before listen. There is no adapter and no silent fallback to the shared token. Microsoft Entra ID (nonprofit tenant) and Supabase Auth remain possible later. They were not configured here, and no paid directory was created.

## Secrets

Compose reads `HOSTED_BOOTSTRAP_PASSWORD` from the environment. `.env` is not committed. The one-time generated password, if the operator does not set one, is printed once on the server's stdout at first boot. It is not written into the page.

## Request boundary

`Host` must be `localhost`, `127.0.0.1`, or `::1` unless `HOSTED_ALLOWED_HOSTS` names more. Any other host, including a DNS-rebinding name pointed at loopback, gets 421 on every path. The public name `lab.strugglebussolutions.org` is not on that list.

`Content-Length` must be a non-negative integer. A negative or non-numeric value is 400 and the body is not read. JSON nested more than 32 levels is 400. The shared development token, when that mode is on, is compared with `hmac.compare_digest`.

`/api/state` does not return the storage path.

Export is limited by `HOSTED_EXPORT_MAX_BYTES` (512 MiB). A larger store is 413. The temporary export directory is removed after the response is built.

Web Serial refuses 1200 baud before the browser requests or opens a port. That rate is the Maple reset-to-bootloader signal. The page still does not write. Closing a port that was opened at another baud can still drop DTR.

## Limits

Request `Content-Length` and decoded capture size are both capped. The store has a byte cap. The queue has a cap. Export deletes its temporary directory after the response is built.
