# Development status

| Area | State |
| --- | --- |
| Phase 1 `grok/hosted-protocol-lab` @ `55f414f` | Frozen. Not moved. |
| Phase 2 `grok/hosted-platform-phase2` @ `a9ab048` | Frozen for this work. Draft PR #6. Not updated and not merged. |
| Phase 3 `grok/hosted-platform-phase3` | Active. Persistence checkpoint `9192950`. This commit adds `PostgresStore`, the HS256 simulator, the MCP handshake, and diagnostics. |
| HTTP store | SQLite. `HOSTED_DATABASE_URL` refuses to start the API. |
| PostgreSQL | `PostgresStore` is implemented. Not executed in this sandbox. CI on this branch is the intended run. Not Supabase. |
| Entra / Supabase Auth | Names still fail closed unless `HOSTED_IDENTITY_SIMULATION=1` plus issuer, audience, and secret. That path is HS256, not the provider. |
| MCP | Authenticated JSON-RPC `initialize`, `tools/list`, `tools/call`. No third-party client was connected. |
| Compose | Default file still has no `POSTGRES_PASSWORD`. Phase 2 Actions run 50866728857 passed on `a9ab048`. This branch does not run that workflow. `hosted-phase3.yml` is the workflow for this branch. |
| Firmware, USB, RF | Owned by primary Claude. Not edited. |

Phase 2 behavior that this branch still carries: the API polls and the worker analyzes; local accounts, CSRF, and audit stay; the shared token is loopback-only; Web Serial in tests is simulated. The frozen phase 2 tip is `a9ab048`. Takeover was last observed at `fcb2b5ea` and was not merged.
