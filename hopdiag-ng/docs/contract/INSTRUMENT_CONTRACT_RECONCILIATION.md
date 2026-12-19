# Instrument contract: reconciliation with Grok's proposal (PROVISIONAL)

Status: **provisional, no schema adopted, nothing stored has changed.** Grok's proposal (`research/hopdiag-independent-audit`
@ `f642a18`, copied unchanged with matching hashes into `proposed_grok_f642a18/`) is compared here with what is
implemented (`hdng-session/1`, `docs/beta/CAPTURE_RECORD_FORMAT.md`). The reconciliation is executable:
`host/hdcoll/contract.py` projects every stored capture into the proposed envelope, and
`host/tests/test_contract_envelope.py` validates the projection for all four kinds of capture (simulated, replayed,
MPM-v2 emulator, imported) against the proposed schema widened only by the deviations below.

## Decisions (proposed; final after Grok's and Codex's review)

| Topic | Implemented (`hdng-session/1`) | Proposed (Grok) | Reconciled |
|---|---|---|---|
| Provenance | `SIMULATED`, `RECORDED`, `LIVE-UNVALIDATED`; `LIVE-VALIDATED` reserved, never written | `SIMULATED`, `RECORDED`, `LIVE-UNVALIDATED`, `HARDWARE-VALIDATED` | **Adopt `HARDWARE-VALIDATED`** in place of the reserved spelling. Nothing to migrate: no record carries it. Lower-case `validation_level` in capability files maps one to one |
| Validation level of a descriptor | one flag per descriptor (`hardware_validated`) | per instrument and per operation | **Adopt per operation.** The application path to the MPM-v2 bench stays `live-unvalidated` until the Sonoff session acceptance passes, even where the bench's own operation was measured upstream. This deviates from the example's instrument-level `hardware-validated` |
| Outcomes | `completed`, `refused`, `no_response`, `host_refused`, `device_error`, `corpus_gap` | `ok`, `empty_quiet`, `instrument_limit`, `no_response`, `device_reset`, `guard_refused` | **Keep native values in records, project to the proposed ones** (`completed` with/without records → `ok`/`empty_quiet`; `refused` → `instrument_limit`; `host_refused` → `guard_refused`; a reset line seen → `device_reset`). `corpus_gap` and `device_error` have no proposed equivalent; since P1-2 (Grok `8ddbc95`) they are projected as themselves and added to the outcome enum as deviations, so "the recording does not hold this step", "the instrument reported an error" and "the device did not answer" stay distinct |
| Clock domains | implicit per instrument | `stm32_micros_polled`, `cc2652_rf_timer_1us`, `host_monotonic_ns`, `tool_delta_us` | **Adopt**, plus `sim_device_us` for the simulator's model clock (deviation: a simulated clock is neither of the hardware clocks). Replays keep the recording instrument's domain |
| Data level | implicit in the line type | `raw_air_bits`, `payload_bytes` | **Add `post_sync_bytes`** (deviation). The IRX4 and MPM-v2 `@raw` lines are the bytes after the radio matched a sync word; calling them raw air bits would hide that the sync and everything before it is not in them. `raw_air_bits` stays for captures that really hold them (none today) |
| Operator phases | `tx_off`, `tx_on`, `startup`, `link_rest`, `link_<control>_<position>`, `rx_only` | example: `tx_only`, `bound_idle`, `control_step` | **Keep the native names in records** (they carry the control and position, which the analysis needs). The projection adds `phase_proposed` for comparison. Grok's names are coarser views of the same states |
| Capability descriptor | `hdng-instrument-caps/1` (MPM-v2), `hdng-instrument-capabilities/2` (IRX4) | `hdng-instrument-caps/3`, one shape | **Adopt v3 once reviewed.** Grok's two examples validate against Grok's schema (checked with `jsonschema` during this reconciliation; not yet a test). The application keeps reading v1/v2 until v3 files are generated from them by a converter with a test, not by hand |
| Acquisition request | engine request dict (`kind`, `rate`, `ch`, `sync`, `len`, `seconds`, ...) | `hdng-acquisition-request/3` | **Adopt as the external shape** for missing-evidence requests from Codex (see `RX_TX_INTERFACE.md`). The engine keeps its internal dict; the RX planner translates |

## Not changed until review

Stored records, `.lines`, `index.jsonl`, finding ids and the frozen `result.json` shape are unchanged. No migration was
run. Every decision above is reversible: they are confined to the projection module and to documentation.
