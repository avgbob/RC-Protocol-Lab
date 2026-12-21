# AI research integration

The lab exposes deterministic tools. No tool calls a model. No tool opens a serial port or sends a firmware or RF command.

`GET /api/agent/tools` and `POST /api/agent/invoke` require a signed-in account. `POST /api/mcp` accepts:

```json
{"jsonrpc":"2.0","id":1,"method":"tools/list"}
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"list_evidence","arguments":{}}}
```

`tools/call` for `analyze_evidence` still requires the exact consent sentence. Unknown names and the forbidden set (`open_serial`, `write_serial`, `firmware_flash`, `rf_start`, `transmit`, `shell`, `exec`, and the other names in `agent.FORBIDDEN`) return an error. A contributor only sees their own evidence. `compare_results`, `record_hypothesis`, and `propose_experiment` are refused for a contributor, on both `/api/agent/invoke` and `/api/mcp`. The hypothesis author is the signed-in account. A supplied name is `described_as`, not attribution. `evidence_report` is markdown built from stored rows. `model_called` is false.

## Providers

OpenHands on the operator's Docker host, Microsoft Foundry, Azure OpenAI, and Claude can call this HTTP API as a tool server. The interface does not import those SDKs and does not store their keys. Pointing an agent at `/api/mcp` is future work. It was not done here. A self-hosted OpenHands install is not granted a session unless an operator signs in and confirms analysis.

An agent must not receive the bootstrap password, a firmware tool, or a way to skip the consent sentence.
