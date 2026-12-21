# Security model

The hosted lab is read-only toward instruments. It does not open a serial port, flash firmware, or send an RF command. Authorization to analyze a file is not authorization to transmit.

## Accounts

`HOSTED_AUTH=local` is the deployment default.

| Role | Can do | Cannot do |
| --- | --- | --- |
| administrator | accounts, audit, export, all evidence, analysis | serial, firmware, RF |
| researcher | read evidence, run approved analysis, hypotheses, experiments, reports | create accounts, export the whole store, serial |
| contributor | submit and read their own evidence, queue analysis of their own evidence | other people's evidence, export, audit, serial |

Passwords are stored as scrypt hashes. The password is not written to the audit log and is not put in the HTML.

Sessions are random secrets. The database stores only SHA-256 of the secret. The browser gets an `HttpOnly` `SameSite=Strict` cookie. Cookie writes also require `X-CSRF-Token`. A bearer token is returned only when the client sends `X-Return-Token: 1`, for non-browser tools.

Eight failed sign-ins per username and client address in five minutes return 429. The limiter is per API process.

Evidence submission and job creation still require the exact sentence `I authorize analysis of this capture`.

## What is not a public deployment

`HOSTED_AUTH=dev-token` embeds a shared token and accepts `X-HDNG-Token`. The process refuses to bind anything except loopback in that mode. Do not publish that mode.

Selecting `entra` or `supabase` exits before listen. There is no adapter and no silent fallback to the shared token. Microsoft Entra ID (nonprofit tenant) and Supabase Auth remain possible later. They were not configured here, and no paid directory was created.

## Secrets

Compose reads `HOSTED_BOOTSTRAP_PASSWORD` from the environment. `.env` is not committed. The one-time generated password, if the operator does not set one, is printed once on the server's stdout at first boot. It is not written into the page.

## Limits

Request `Content-Length` and decoded capture size are both capped. The store has a byte cap. The queue has a cap. Export deletes its temporary directory after the response is built.
