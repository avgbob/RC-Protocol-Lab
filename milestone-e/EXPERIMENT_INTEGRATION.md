# Experiment integration (Milestone E, R8)

How an experiment is tied to the exact configuration the firmware ran, and what its evidence record holds. The record is written by the workbench backend (`milestone-e/backend/workbench.py`, `GUI_BACKEND_INTERFACE.md`).

## 1. Order of a run

1. Open a session: `HELLO` (with a nonce on images that echo one), `CAPS`, `VERBS`, then `CFG`. Nothing earlier is believed after a (re)connect.
2. Arm: the four physical confirmations P, M, R, F, and a lease of 1–120 s.
3. Apply the candidate: the full SET sequence, `VALIDATE` (the firmware's hash must equal the host's), `APPLY <h> [BIND <s>]`, STATUS until the restart, then `CFG`.
4. A run may start only when that `CFG` readback equals the **independently** derived configuration (source `CU`, address, hops, digest), with bind context 0 or 1, in **this** session. Bind context 2 (a radio bind) is never effective.
5. Per-run authorization: the operator types the run's sentence; it is never reused. In emulated mode the sentence is a labelled placeholder (`operational: false`).
6. Observations are the operator's statements (`binding_confirmed`, `control_response`, `no_response`, `aircraft_led`, `note`), stored apart from firmware evidence, never inferred.
7. The run ends by the operator, or by any revocation (STOP, lease, link watchdog, radio TX change, radio bind, USB loss…), which seals it as aborted.

## 2. Association rules

- A run belongs to one session (`session_id`) and one transaction. A response from an earlier session is never attributed to it.
- The configuration of a run is **what CFG read back** at its start, not what was sent.
- A revocation during the run seals it at once (`aborted: true`, `stop_reason: "revoked: REVOKED_*"`).

## 3. The evidence record

Written once as `runs/<run_id>.json`, with `runs/<run_id>.sha256` holding the SHA-256 of that exact text. `GET evidence/<run_id>` recomputes it and reports `intact`.

| Field | Meaning |
|---|---|
| `format` | `rc-lab-run/emulated` (a hardware record will have its own format) |
| `run_id`, `session_id`, `mode`, `hardware` | identification; `hardware` is false unless a real port was open |
| `image` | the firmware actually loaded: `name`, `elf`, `elf_sha256`, `binary`, `binary_sha256` |
| `fw` | the `fw=` identity the module reported |
| `candidate` | the candidate document as stored (immutable for references) |
| `transaction` | the full transaction: every state with its basis (the firmware's own replies), `expected`, `readback` (`src`, address, row, order, hops, A1 count, flags, overrides, `bind_context`, `digest`, `fw_epoch`), `bind` |
| `authorization` | the typed text, `placeholder`, `operational` |
| `definition_id`, `started_utc`, `stopped_utc`, `stop_reason`, `aborted` | the run's frame |
| `observations` | the operator's statements, each with `kind`, `value`, `note`, `by: "operator"`, `utc` |
| `diagnostic` | what firmware evidence the record carries: the readback digest and the logger epoch `fw_epoch` of the restart, which ties the module's diagnostic log (IDENT record of that epoch) to this configuration |
| `evidence_complete` | true only for a run stopped by the operator with a verified readback |

**Not yet in the record:** the module's own `P,` log lines of the run. The emulated backend does not keep them. A hardware backend must store them raw, before any parsing, and name the IDENT record of `fw_epoch`.
