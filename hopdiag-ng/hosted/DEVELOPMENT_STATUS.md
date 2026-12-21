# Development status

| Area | State |
| --- | --- |
| Phase 1 branch `grok/hosted-protocol-lab` @ `55f414f` | Frozen integration baseline. Draft PR #5. |
| Phase 2 branch `grok/hosted-platform-phase2` | Active. Review corrections through P2-009. Draft PR #6. Not merged. |
| Takeover tip `4dcbf51` | Fetched, not merged into this correction. Experimental c3x firmware on that branch was not replayed here. |
| Host allowlist, bad Content-Length, export cap, 1200 baud refusal, job exceptions | Implemented and covered by `test_phase2.py`. |
| Local accounts, CSRF, audit, rate limit | Implemented and tested on loopback. |
| Shared page token | Tests and `HOSTED_AUTH=dev-token` on loopback only. Refused otherwise. |
| Entra ID / Supabase Auth | Investigated only. Selecting either name refuses to start. |
| SQLite job claim, lease recovery, provenance | Tested in this sandbox. |
| PostgreSQL / Supabase | Schema and fail-closed client only. No server was started. |
| Docker Compose | SQLite file no longer interpolates `POSTGRES_PASSWORD`. Postgres is an overlay that still requires a password. Not built and not started here. |
| API / worker split | The API waits. The worker thread or `worker.py` runs analysis. Tested in-process. The Compose job was not run here. |
| Web Serial | Simulated in Chromium. No physical device. |
| AI tools | Deterministic HTTP and a small MCP-shaped endpoint. No model call. |
| Firmware, USBCTL2, timing | Owned by primary Claude. Not edited in this correction. |
