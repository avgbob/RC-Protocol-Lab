# Shared interface contracts: core lab (Claude) and hosted platform (Grok)

Purpose: neither agent implements an incompatible version of the same thing.

Every shared interface has:

- **one owner**, who changes it;
- a **versioned format**;
- a **machine check**: `contracts/validate.py`, tested by `contracts/test_contracts.py`, which runs in the takeover combined regression.

A change to a shared interface follows four rules:

1. It is a commit that edits this file and the schema together.
2. It bumps the format version on any incompatible change.
3. It adds or updates the test.
4. It is announced in the other agent's handoff folder (`takeover/handoffs/`).

## Ownership

| Interface | Owner | Format / location | The other agent |
|---|---|---|---|
| Protocol-1 USB control (verbs, replies, confirmations, leases, reconnect semantics incl. c3x `NEED_HELLO`) | **Claude** | `hopdiag-usb-audit/CONTROL_PROTOCOL.md`; host layer `hopdiag-ng/host/p51ctl_link.py` | **Hosted never implements or proxies control.** No serial writes; a hosted control path would need a separate design, security review and operator authorization |
| Read-only transports (sim, replay, web-serial, native-serial) | **Grok** | `hopdiag-ng/hosted/TRANSPORT_CONTRACT.md` | Claude's local recorder uses the same names; the local tool adds `usb-cdc-tool` |
| Capture manifest | shared, **Claude** edits | `contracts/schemas/capture-manifest-1.json` (`rc-lab-capture-manifest/1`) | Hosted `/api/evidence` already conforms (tested) |
| Hosted HTTP API | **Grok** | `hopdiag-ng/hosted/HOSTED_API_CONTRACT.md` | Claude consumes it only through tests |
| HOPDIAG log analyzer entry point (`analyze_capture`, the `CONFIRM` phrase, the H-record rule) | shared, **Claude** edits (analysis core) | `hopdiag-ng/app/hopdiag_log_analyze.py` | One implementation, imported by both the localhost app and hosted. The strict `*HH`-ends-the-record rule stays (issue #4) |
| Experiment definitions | **Claude** | `hdng-experiment-definition/1` (`p51-v13/contributor-r2-run/*.experiment.json`); the generalized schema arrives with the transition engine and Milestone E | Hosted stores definitions as opaque JSON plus their SHA-256 and `definition_format`. It never executes one |
| Evidence / hypothesis / experiment / finding registry records | shared, **Claude** edits | `contracts/schemas/registry-record-1.json` (`rc-lab-registry-record/1`) | Hosted tables (`hypotheses`, `experiments`, `findings`) map to these records; Grok's Postgres/Supabase work should store the record JSON unchanged |
| Instrumented timing records (`TI_*`) and the validation evidence ZIP | **Claude** | `takeover/timing/TIMING_INSTRUMENTATION.md`; `hopdiag-usb-audit/host/p51_validation.py` | Hosted may analyze them as evidence; it must not reinterpret their criteria |
| Authentication, authorization, deployment, storage engine, Web Serial UI, background workers, agent APIs | **Grok** | `hopdiag-ng/hosted/*` | Claude reviews on integration only |

## Invariants both agents keep

1. **No RF, firmware or control command from any hosted or browser path.** `commands_enabled: false` everywhere.
2. **Loopback only, single operator, until authentication and production security are implemented *and independently evaluated*.** Keep:
   - the Host allowlist (421 for anything else);
   - the loopback port binding;
   - no CORS;
   - the custom token header.

   Do not widen `HOSTED_ALLOWED_HOSTS` in any committed default.
3. **Web Serial never opens at 1200 baud.** That is the Maple reset-to-bootloader signal on MULTI modules.
4. **Original bytes are stored unchanged and named by SHA-256.** Evidence classes are operator labels, never promoted by software.
5. **Opening a USB serial port asserts DTR.** On a c3x module that is a new connection: unread input from before is discarded, and HELLO is required before any state-changing command. Hosted capture is read-only, so this only means that opening a port is never "silent".
