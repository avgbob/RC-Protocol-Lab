# GUI ↔ backend interface for the Experiment Workbench (Milestone E)

**For the Concept D session.** This is the functional interface; it implies no visual design. The backend is implemented in `milestone-e/backend/workbench.py`, with an HTTP adapter in `milestone-e/backend/workbench_http.py`.

**Two backends are available today, and neither is hardware:**

| `mode` | What answers | Label the GUI must show |
|---|---|---|
| `emulated` | the **compiled** Milestone E firmware (`p51r2e1` ELF) executed in Unicorn, with the radio and USB modelled (`takeover/verification/usbctl3_emu.py`) | "Simulation: emulated firmware, no hardware" |
| `fixture` | canned responses from `milestone-e/fixtures/backend/*.json` | "Fixture data, no firmware" |

A `serial` mode exists in code (`p51ctl_link.SerialTransport`) and is **disabled** until hardware acceptance. Requesting it returns `403 HARDWARE_NOT_AUTHORIZED`. The GUI never presents simulated results as connected hardware: every response carries `"mode"` and `"hardware": false`.

**Conventions.**
- JSON over HTTP on loopback.
- Every response has `ok`, `mode`, `hardware`, and on failure an `error` object: `{code, message, recoverable, field?}`.
- **Time:** `host_ms` (monotonic) and `wall_utc`. The firmware epoch is `fw_epoch`.

## Endpoints

| Method and path | Body | Returns |
|---|---|---|
| `GET /api/workbench/capabilities` | — | `rc-lab-capabilities/1` (`FIRMWARE_CAPABILITY_SCHEMA.md`) |
| `GET /api/workbench/candidates` | — | `{references: [candidate…], candidates: [candidate…]}`. References are immutable |
| `POST /api/workbench/candidates` | `{candidate}` or `{duplicate_of: "ref-RX04", label}` | the stored candidate (new `candidate_id`) |
| `POST /api/workbench/validate` | `{candidate}` | `{valid, errors: [{code, field, message}], derived}` (`CANDIDATE_SCHEMA.md`). Host-side only: nothing is sent to firmware |
| `POST /api/workbench/session/open` | `{mode, port?}` | `{session_id, capabilities, ownership: "radio"}`: opens, HELLO, CAPS, VERBS, CFG |
| `POST /api/workbench/session/arm` | `{confirmations: {P, M, R, F}, lease_s}` | `{ownership: "computer", lease_s}`, or `error.code` among `PREREQ_MISSING`, `AUTOBIND`, `BIND_ACTIVE`, `OPTION_NOT_PERMIT`, `NOT_P51` |
| `POST /api/workbench/apply` | `{candidate_id}` | the **transaction** (below); returns when it reaches `effective`, `mismatch`, `refused`, `cancelled` or `unknown` |
| `GET /api/workbench/state` | — | `{ownership, transaction, effective, status}` |
| `POST /api/workbench/stop` | — | STOP: ownership returns to the radio; revert as the contract says |
| `POST /api/workbench/restore-baseline` | — | applies the EdgeTX preset explicitly and reads it back |
| `POST /api/workbench/experiment/start` | `{candidate_id, definition_id, authorization_text}` | `{run_id, steps}`. Per-run authorization is the operator's typed sentence; it is **never** reused |
| `POST /api/workbench/experiment/observation` | `{run_id, step, kind, value, note}` | stores an operator observation (`kind` below) |
| `POST /api/workbench/experiment/stop` | `{run_id}` | `{run}`: the run is preserved, immutable |
| `GET /api/workbench/evidence/{run_id}` | — | the run's evidence record (`EXPERIMENT_INTEGRATION.md` §3) |

## Transaction object

```json
{"transaction_id": "tx-0003", "candidate_id": "cand-…", "candidate_hash": "1f2e3d4c",
 "states": [
  {"state": "requested",  "basis": "REQUESTED_CU (11 SET lines)", "host_ms": 0},
  {"state": "validated",  "basis": "PENDING_CU_1f2e3d4c equals host hash 1f2e3d4c", "host_ms": 40},
  {"state": "pending",    "basis": "firmware pending hash", "host_ms": 40},
  {"state": "staged",     "basis": "APPLIED_CU", "host_ms": 61},
  {"state": "applied",    "basis": "STATUS act=RXCU after restart (e=7)", "host_ms": 120},
  {"state": "effective",  "basis": "CFG dg=1A2B3C4D equals independently derived 1A2B3C4D", "host_ms": 141}],
 "final": "effective",
 "readback": {"src": "CU", "address": "55090013F1", "row": 3, "order": 0, "hops": [21,52,36,68],
              "a1_count": 28, "flags": {"grid": true, "listen": true, "cold_a1": false, "reconnect": false},
              "overrides": [], "digest": "1A2B3C4D", "fw_epoch": 7},
 "expected": {"digest": "1A2B3C4D", "address": "55090013F1", "hops": [21,52,36,68]},
 "mismatch": null}
```

**`final` values:**

| Value | Meaning | `error.recoverable` |
|---|---|---|
| `effective` | readback equals the independent derivation | — |
| `mismatch` | readback differs; `mismatch` lists the fields | true: restore baseline |
| `refused` | firmware ERR code, with the code | true |
| `cancelled` | revoked before the commit point: STOP, boundary, radio action, watchdog; the reason is given | true |
| `unknown` | no readback since the last boundary | true: reconnect, HELLO, read again |

## Operator observation kinds (`EXPERIMENT_INTEGRATION.md`)

- `binding_confirmed`: the aircraft indicates bound.
- `control_response`: a named surface or motor responded.
- `no_response`.
- `aircraft_led`: free value.
- `note`.

Observations are the **operator's** statements. They are stored apart from firmware evidence, and are never inferred from RF replies.
