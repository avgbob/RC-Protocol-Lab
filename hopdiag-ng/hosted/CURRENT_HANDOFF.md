# Handoff for primary Claude

Baseline to integrate: `grok/hosted-protocol-lab` at `55f414f9d0f5acd5e87f6c5315f8f33cfd2efb41` (draft PR #5). That branch was not moved.

Continuation: `grok/hosted-platform-phase2`. It contains takeover through `f9bfabc`, then the phase 2 accounts and job work. Not merged into takeover. `main` was not modified. Firmware was not modified.

Please review this branch and integrate it. Do not treat the Dockerfile or Compose file as a running service.

## Takeover after the baseline

`origin/claude/unified-protocol-lab-takeover` was fetched at `4251129688ad73b872c4a1b5e86537da2e1f8ac8`. That tip already contains the PR #5 merge and `095c265` (11 hosted defects), plus later experimental c3x firmware and timing notes. Those commits were **not** merged into this branch. Merging them would replay the phase-1 hosted tree on top of the account model and would copy the experimental firmware this branch does not own.

The defects from `takeover/PR5_HOSTED_INTEGRATION_REVIEW.md` that were still missing here are now ported onto the phase 2 model:

- Host allowlist. Anything else gets 421, including `GET /`.
- Negative or non-numeric `Content-Length` is 400 before the body is read.
- JSON nested deeper than 32 levels is 400.
- Export temporary directories are removed. Exports over `HOSTED_EXPORT_MAX_BYTES` (512 MiB) are 413 and are not returned as a zip.
- A job exception other than a normal analyzer failure is stored as `failed` and the worker continues. Expired leases are still requeued once, then failed. The worker also calls `recover_abandoned` about every 30 seconds.
- Blob temps stay unique and fsynced. That was already true on this branch.
- Web Serial refuses 1200 baud before `requestPort` / `port.open`.
- `/api/state` does not include the storage path.
- The shared token is compared with `hmac.compare_digest`.
- `deploy.sh` still exits non-zero when Docker is absent, including when this sandbox has no Docker client.

The stricter H-record rule is unchanged: `*HH` ends the record, and only CR/LF is removed. The analyzer scripts were not edited. The cancel path still drains stdout and stderr on threads so a full pipe cannot stall the child. Takeover's copy polls and only calls `communicate` after the child exits or is killed; that deadlock fix was kept.

## What this phase added

Local accounts (administrator, researcher, contributor), session cookies, CSRF on cookie writes, login rate limiting, and an audit log. The hosted page in local mode does not embed an API token. The shared token remains only for loopback tests and is refused on any other bind. Entra ID and Supabase Auth are refused if selected, because no adapter is connected.

SQLite jobs are claimed with `BEGIN IMMEDIATE` so two connections cannot take the same job. Identical bytes stay one blob and keep separate submission rows. Corrupt blobs are not exported. Backup and restore scripts work on a store directory without Docker.

Web Serial was exercised with a fake `navigator.serial` in Playwright. No port was written. Opening a real USB CDC port can still change DTR; the page says so and points at `takeover/verification/DTR_RECONNECT_GUARANTEES.md`. Read-only code is not a claim that opening the port has no hardware side effect.

The agent surface is still deterministic. `POST /api/mcp` lists and calls the same tools. It does not call a model and it refuses serial tools.

## Not done

No container was built or started. PostgreSQL was not executed: embedded startup failed (`chown` rejected, `su` could not drop root). The Postgres DDL and insert SQL were not applied to a server and not to a live Supabase project. No DNS, no Azure, no hardware, no RF, no firmware command. GitHub Actions workflow `.github/workflows/hosted-docker.yml` is in the branch and was not observed running from this sandbox. `lab.strugglebussolutions.org` is not configured.
