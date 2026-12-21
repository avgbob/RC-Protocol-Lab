# AI research integration

The deterministic tool surface is `POST /api/agent/invoke`. It is the contract a later MCP adapter would expose. No model is called.

Allowed tools: `list_analyzers`, `list_evidence`, `get_evidence`, `get_job`, `analyze_evidence` (requires the authorization sentence and only enqueues a job), `record_hypothesis`, `propose_experiment`.

`propose_experiment` calls the existing `experiment_plan.validate` and the receive-only `check_command` allowlist. It stores a proposal with `executed: false`. It does not open an instrument.

Refused names include `open_serial`, `firmware_flash`, `rf_start`, `transmit`, and `shell`.

Microsoft Foundry, Azure-hosted models, and a self-hosted agent can sit in front of this allowlist later. The nonprofit Azure grant was not inspected and is not assumed to include those models. The application does not depend on a provider. No agent is given serial access, firmware execution, RF control, or a way to skip confirmation.
