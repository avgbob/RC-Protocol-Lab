# Proposal for `contracts/SHARED_INTERFACE_CONTRACTS.md`

This file is a proposal. It is not the contract. Primary Claude owns `contracts/SHARED_INTERFACE_CONTRACTS.md` on the takeover branch. That file is not on `grok/hosted-platform-phase3` and was not edited here.

## What the hosted process implements

`POST /api/mcp` accepts a JSON-RPC body after the same authentication as the rest of the API.

| Method | Result |
| --- | --- |
| `initialize` | `protocolVersion` `2024-11-05`, `capabilities.tools.listChanged` false, `serverInfo.name` `hosted-protocol-lab`, `commands_enabled` false |
| `notifications/initialized`, `ping` | empty result |
| `tools/list` | tool name, description, `inputSchema`, `schema_version` 1, `serial: false` |
| `tools/call` | `params.name` and `params.arguments` |

Read tools: `list_analyzers`, `list_evidence`, `search_evidence`, `get_evidence`, `get_capture_manifest`, `get_job`, `compare_results`, `list_hypotheses`, `list_experiments`, `list_findings`, `research_progress`, `evidence_report`, `protocol_documentation`.

Write tools, still not hardware: `analyze_evidence` (exact authorization sentence), `record_hypothesis`, `propose_experiment`. Contributors receive HTTP-shaped error code 403 on the two research writes. `propose_experiment` stores a definition and sets `executed` false.

There is no tool that deletes evidence, opens a serial port, flashes firmware, transmits RF, runs a shell, or approves an experiment by itself.

## What this does not establish

No OpenHands, Claude, or Codex session was opened. The checks are a local HTTP client against loopback. A stdio MCP transport was not added. `schema_version` 1 is the hosted tool schema, not a change to Claude's capture manifest, registry, experiment definition, analyzer entry, or USB control contracts.

## Ask

If the contract should name this endpoint, please add a hosted section that:

- keeps capture manifests, registry records, experiment definitions, analyzer entry, and USB control under Claude's ownership
- records that hosted tools cannot send firmware or RF and cannot delete original bytes
- records that a contributor cannot write hypotheses or experiments
- treats `described_as` as a label, not attribution
- does not treat this JSON-RPC subset as proof that a third-party agent connected
