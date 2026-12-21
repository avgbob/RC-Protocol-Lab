# Known limitations

- Local accounts are a single-process password store. They are not Entra ID and not Supabase Auth.
- The rate limit is in memory in the API process. A second API process has its own window.
- SQLite remains the only database that was executed. Two connections were tested. A crash between `BEGIN IMMEDIATE` and commit is left to SQLite's WAL recovery, which was not power-cycled.
- A worker lease is time-based. A live worker that stops heartbeats is treated as abandoned.
- Export holds the store lock while it reads blobs. A very large store can stall other requests. There is no streaming export.
- Browser Web Serial tests replace `Navigator.prototype.serial`. They do not open a USB device, so they do not measure DTR, reset, or re-enumeration.
- The page default baud is 115200. Claude's note G5 says the 1200-baud DTR reset is not used by repository tools. This page still warns that close drops DTR.
- `POST /api/mcp` is a JSON shape compatible with a tool call. It is not a registered MCP server and it was not connected to OpenHands, Foundry, Azure OpenAI, or Claude.
- Docker Compose publishes `127.0.0.1:8088` only. It is not a public deployment of `lab.strugglebussolutions.org`.
- The review ZIP was not rebuilt.
