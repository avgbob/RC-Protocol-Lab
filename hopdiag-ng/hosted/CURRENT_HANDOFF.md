# Handoff for primary Claude

Baseline to integrate: `grok/hosted-protocol-lab` at `55f414f9d0f5acd5e87f6c5315f8f33cfd2efb41` (draft PR #5). That branch was not moved.

Continuation: `grok/hosted-platform-phase2`. It contains takeover through `f9bfabc` plus the phase 2 work. Not merged. `main` was not modified. Firmware was not modified.

Please review. Do not treat the Dockerfile or Compose file as a running service.

## What this phase added

Local accounts (administrator, researcher, contributor), session cookies, CSRF on cookie writes, login rate limiting, and an audit log. The hosted page in local mode does not embed an API token. The shared token remains only for loopback tests and is refused on any other bind. Entra ID and Supabase Auth are refused if selected, because no adapter is connected.

SQLite jobs are claimed with `BEGIN IMMEDIATE` so two connections cannot take the same job. Expired worker leases are requeued once and then failed, not marked successful. Cancel requested before finish stays cancelled. Identical bytes stay one blob and keep separate submission rows. Corrupt blobs are not exported. Backup and restore scripts work on a store directory without Docker.

Web Serial was exercised with a fake `navigator.serial` in Playwright: permission refusal, partial lines, reconnect, backpressure, disconnect, duration limit, and IndexedDB recovery after the page is closed. No port was written. Opening a real USB CDC port can still change DTR; the page says so and points at `takeover/verification/DTR_RECONNECT_GUARANTEES.md`.

The agent surface is still deterministic. `POST /api/mcp` lists and calls the same tools. It does not call a model and it refuses serial tools.

## Not done

No container was built or started. PostgreSQL was not executed: embedded startup failed (`chown` rejected, `su` could not drop root). The Postgres DDL and insert SQL were not applied to a server and not to a live Supabase project. No DNS, no Azure, no hardware, no RF, no firmware command. GitHub Actions workflow `.github/workflows/hosted-docker.yml` is in the branch and was not observed running from this sandbox.
