# Development status

| Area | State |
| --- | --- |
| Phase 1 branch `grok/hosted-protocol-lab` @ `55f414f` | Frozen integration baseline. Draft PR #5. |
| Phase 2 branch `grok/hosted-platform-phase2` | Active. Review corrections for P2-001 through P2-006. Draft PR #6. Not merged. |
| Takeover tip `4251129` | Fetched, not merged. Contains the PR #5 integration, the 11 hosted fixes, and experimental c3x firmware. The still-relevant fixes were ported here instead of replaying that tree. |
| Host allowlist, bad Content-Length, export cap, 1200 baud refusal, job exceptions | Implemented and covered by `test_phase2.py`. |
| Local accounts, CSRF, audit, rate limit | Implemented and tested on loopback. |
| Shared page token | Tests and `HOSTED_AUTH=dev-token` on loopback only. Refused otherwise. |
| Entra ID / Supabase Auth | Investigated only. Selecting either name refuses to start. |
| SQLite job claim, lease recovery, provenance | Tested in this sandbox. |
| PostgreSQL / Supabase | Schema and fail-closed client only. No server was started. |
| Docker Compose | Written. Not built and not started here. |
| Web Serial | Simulated in Chromium. No physical device. |
| AI tools | Deterministic HTTP and a small MCP-shaped endpoint. No model call. |
| Firmware, USBCTL2, timing | Owned by primary Claude. This branch only merged their commits. |
