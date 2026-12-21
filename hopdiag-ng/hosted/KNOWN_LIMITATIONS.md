# Known limitations

- Local accounts are a single-process password store. They are not Entra ID and not Supabase Auth.
- The rate limit is in memory in the API process. A second API process has its own window.
- SQLite remains the only database that was executed. Two connections were tested. A crash between `BEGIN IMMEDIATE` and commit is left to SQLite's WAL recovery, which was not power-cycled.
- A worker lease is time-based. A live worker that stops heartbeats is treated as abandoned.
- Export holds the store lock while it reads blobs. A very large store can stall other requests. There is no streaming export.
- PostgreSQL and Supabase remain schema and a fail-closed client. They were not executed. The running store is SQLite.
- `compose-smoke.sh` is the deployment test. It was not run in this sandbox because Docker is absent. Actions run 50862325413 showed the previous Compose file failing before startup. The corrected workflow has to be read from GitHub Actions, not from this machine.
- A backup is a consistent SQLite snapshot plus a later blob copy. It is not a crash-consistent freeze of in-flight `*.tmp` files. `kill -9` while `restore.sh` is copying into the destination can leave a partial store. An error raised inside the restore process rolls back only the files that restore created.
- `POST /api/hopdiag-log/analyze` waits up to the analyzer timeout. With no worker it returns 504 and leaves the job queued. It does not run the analyzer in the API process.
- Browser Web Serial tests replace `Navigator.prototype.serial`. They do not open a USB device, so they do not measure DTR, reset, or re-enumeration.
- The page refuses 1200 baud before opening. That does not make a later close at 115200 side-effect free. Claude's note G5 says repository tools do not use the 1200-baud reset. This page still warns that close drops DTR.
- `POST /api/mcp` is a JSON shape compatible with a tool call. It is not a registered MCP server and it was not connected to OpenHands, Foundry, Azure OpenAI, or Claude.
- Docker Compose publishes `127.0.0.1:8088` only. It is not a public deployment of `lab.strugglebussolutions.org`.
- The review ZIP was not rebuilt.
