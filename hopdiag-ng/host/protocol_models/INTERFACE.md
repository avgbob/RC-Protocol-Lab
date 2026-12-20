# Offline source-derived protocol models

Run `python host/protocol_models/predict.py host/protocol_models/examples/recorded_f35_bind.json` from `hopdiag-ng`. Import `assess(observation)` from `host/protocol_models/predict.py` for Claude's planner. It returns `hdng-source-prediction/1` with **all** candidate models, per-model missing inputs and contradictions, source commit/file/function, property evidence IDs, ranked passive experiments, and an always-open unknown-protocol alternative. It never selects a protocol or authorizes transmission. The planner should use `ranked_experiments`, then call `assess` again on the new evidence. A filename, protocol label, or fingerprint rank is ignored.

`identity_hex` requires `identity_evidence_id`. A candidate F35 A0/A1 `bind_payload_hex` requires `bind_evidence_id`. Channel observations require `{channel, domain, phase, evidence_id}`; only phase-resolved **operational** channels in the same domain can contradict predicted operational membership. Domains are `NRF24_1MHZ_INDEX`, `A7105_REGISTER_CHANNEL`, or `CC2500_REGISTER_CHANNEL`; a numeric channel from another chip is never compared. `capture_id` and `data_level` (`RAW_RF`, `DECODED_PAYLOAD`, `SIMULATED`, `UNKNOWN`) are copied into each prediction. Returned source-derived channels are hypotheses until independent captures test them. The example's original text has SHA-256 `ad513d4f3d6cfb2c1a52537a004b840e68ae23d70731f249b08fbfd899f3c2a8`; it contains decoded payloads and cannot validate RF sync, whitening, FEC, or hardware reception.

## Coverage at this milestone

| Source-reviewed model | Inputs for channel rule | Output | Limit |
|---|---|---|---|
| SGF22/F35 | 3 identity bytes from candidate A0/A1 | address and 4-channel order | Reuses `instruments/f35_observe.py`; F35 variant only |
| Bayang Std, DHD D4 | 4 or 5 `rx_tx_addr` bytes, subtype | 4-channel order; address with 5 bytes | Other subtypes retain candidate common rule but are not asserted |
| CX10 common | normalized 4-byte ID | 4 channels, fixed XN297 address | subtype framing unresolved; Q2X2 branch not modeled |
| H8 3D Std | 4-byte ID | 4-channel order | H20H/H20Mini/H30Mini stock maps not modeled |
| FlySky AFHDS2A | table-bearing 38-byte bind packet from phases 1-3 | 16 advertised A7105 register channels | phase 4 clears table; start phase unknown |
| FlySky Std, CX20 | 4-byte ID and subtype hypothesis | 16-channel order | A7105 channel mapping needs receiver-side validation |

The full census lists 107 MultiProtocol declaration records and 280 subtype rows. Six families have reviewed channel functions; all other rows retain `unknown_or_unsupported`. AFHDS2A seed reconstruction, KN and Redpine seeded hopping, DSMX channel/SOP/CRC rules, and negotiated or adaptive behavior remain pending source review and independent evidence. The fingerprint extract may miss computed rules: its Bayang constant bind channel is not an operational hop table. Source-derived predictions describe the MultiProtocol implementation, not independently demonstrated stock transmitters.

Focused regression: `python host/tests/test_protocol_models.py`. It tests the recorded bind text separately from synthetic identities, changed and incomplete identities, wrong labels, contradictions, phase ambiguity, abstention, and deterministic census generation. It does not test physical reception.

