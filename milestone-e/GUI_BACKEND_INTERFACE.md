# GUI ↔ backend interface for the Experiment Workbench (Milestone E)

**For the Concept D session.** This is the functional interface; it implies no visual design. Interface version `workbench/1` (every response carries `api`). Implemented in `milestone-e/backend/workbench.py`, HTTP adapter `milestone-e/backend/workbench_http.py`, tests `milestone-e/tests/test_workbench_backend.py`.

**What answers, and how it is labelled:**

| `mode` | What answers | Label the GUI must show |
|---|---|---|
| `emulated` (this backend) | the **compiled** firmware image executed in Unicorn: by default the accepted final e1 (`fw=p51r2e3`) `hopdiag-usb-audit/fw/images/milestone-e-e3/firmware.elf.xz` (G-9); `session/open {image}` names `e1`, `e2` or `c4` for the development builds; `WORKBENCH_FIRMWARE_ELF=<elf or elf.xz>` replaces the default with no code change. The USB CDC boundary and the radio's `Update_All`/`protocol_init` are modelled (`takeover/verification/usbctl3_emu.py`); the radio chip is stubbed so the compiled SGF22 RF callback runs (`milestone-e/tests/rf_trace_emu.py`); **the aircraft never answers** (aircraft off) | "Simulation: emulated firmware, no hardware" |
| `fixture` | the GUI's own conformance double (`HDNG_WORKBENCH_FIXTURE=1`); this backend does not serve it | "Fixture data, no firmware" |

`serial` is **refused** here: `403 HARDWARE_NOT_AUTHORIZED`. Who builds it is open (CF-19). Every response carries `"mode"` and `"hardware": false`; `session/open`, `capabilities` and `state` name the image actually loaded (`image {name, elf, elf_sha256, binary, binary_sha256}`), hashed at load, never written into the code. Recorded example responses: `milestone-e/fixtures/backend/*.json` (written by `backend/make_backend_fixtures.py` from one emulated session; ids and times vary).

**Conventions.**
- JSON over HTTP on loopback.
- Every response has `ok`, `mode`, `hardware`, and on failure an `error` object: `{code, message, recoverable, field?}`.
- **Time:** `host_ms` (monotonic) and `wall_utc`. The firmware epoch is `fw_epoch`.
- **Embedding (C-1):** `workbench_http.handle(method, "/api/workbench/<path>", body) -> dict`, the JSON below plus `ok`, `mode`, `hardware`, `api`, and on failure `error` and `_status` (the HTTP status). Standalone, loopback only: `python3 milestone-e/backend/workbench_http.py --port 8765`. Storage: `WORKBENCH_DIR` (default `~/.rc-protocol-lab/workbench`).

## Endpoints

| Method and path | Body | Returns |
|---|---|---|
| `GET /api/workbench/capabilities` | — | `rc-lab-capabilities/1` (`FIRMWARE_CAPABILITY_SCHEMA.md`) |
| `GET /api/workbench/candidates` | — | `{references: [candidate…], candidates: [candidate…]}`. References are immutable |
| `POST /api/workbench/candidates` | `{candidate}` or `{duplicate_of: "ref-RX04", label}` | the stored candidate (new `candidate_id`) |
| `POST /api/workbench/validate` | `{candidate}` | `{valid, errors: [{code, field, message}], derived}` (`CANDIDATE_SCHEMA.md`). Host-side only: nothing is sent to firmware |
| `POST /api/workbench/session/open` | `{mode, image?}` | `{session_id, generation, capabilities, ownership: "radio", image}`: opens, HELLO, CAPS, VERBS, CFG. `image` (emulated only): `e1` (default) or `c4` (the c4 r2 image, no runtime candidates); no free paths |
| `POST /api/workbench/session/arm` | `{confirmations: {P, M, R, F}, lease_s}` | `{ownership: "computer", lease_s}`, or `error.code` among `PREREQ_MISSING`, `AUTOBIND`, `BIND_ACTIVE`, `OPTION_NOT_PERMIT`, `NOT_P51` |
| `POST /api/workbench/apply` | `{candidate_id, bind_s?}` | the **transaction** (below); returns when it reaches `effective`, `mismatch`, `refused`, `cancelled` or `unknown`. `bind_s` 1–30 asks for `APPLY <h> BIND <s>` (C-10) |
| `GET /api/workbench/state` | — | `{ownership, lease_s, transaction, effective, status, session_id, generation, connection, revoked, run, image, bind_until_host_ms, host_ms}`; `status` is the firmware's STATUS line, parsed |
| `POST /api/workbench/emulator/event` | `{event}` | emulated only (C-12): `radio_tx_change`, `radio_bind`, `usb_loss`, `lease_expiry`; returns `state`. The path `fixture/inject` is accepted as an alias |
| `GET /api/workbench/runs` | — | `{runs: [{run_id, candidate_id, label, final, observations, stopped_utc, stop_reason, aborted, evidence_complete, mode}]}` (C-6) |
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

## Answers to the GUI's open items (COORDINATION.md at 68c65c5)

| ID | Answer |
|---|---|
| C-1 | Confirmed: `handle(method, "/api/workbench/<path>", body)`, `_status` for the HTTP status (see Conventions). |
| C-3 | In emulated mode the per-run sentence stays a **placeholder**: `I authorize this aircraft-off run of <candidate_id>`, exact match, wrong text → `403 AUTHORIZATION_REQUIRED` (`field: authorization_text`). Run records store `authorization {placeholder: true, operational: false}`. The operational wording is decided with the hardware gate, not here. |
| C-6 | `GET runs` is served. `fixture_profile` and `fixture_scenario` are not: they are the GUI fixture's. The emulated equivalent of the profile is `session/open {image: "e1" | "c4"}`. |
| C-7 | Confirmed: with no session, `capabilities` is `{source: "none", instrument: null, control: null, candidates: {supported: false}, note}`. |
| C-10 | Confirmed: `{candidate_id, bind_s?}`, integer 1 … `capabilities.candidates.bind_window_max_s` (also under `control`), within the lease remaining. Refusals: `SYNTAX` (out of range), `BIND_EXCEEDS_LEASE` (the firmware's), and **`BIND_ACTIVE`**: the firmware refuses APPLY while a bind runs. With the aircraft off, a computer-initiated bind lasts its whole window, so a second APPLY within it is refused; `state.bind_until_host_ms` says when it ends. The transaction carries `bind {requested_s, context}`; the readback carries `bind_context`. |
| C-11 | Every transaction carries `session_id` and `generation`; `state` carries the current ones. |
| C-12 | Emulated mode raises the four events in the **models**, and the firmware reacts as on hardware: `radio_tx_change` (the radio's receiver number changes → `REVOKED_TX`), `radio_bind` (a radio bind → `REVOKED_BIND`, readback `src=RXnn; bind_context=2`), `usb_loss` (DTR falls → the firmware revokes, `connection: "lost"`; open a new session), `lease_expiry` (module time jumps past the lease → `REVOKED_LEASE`). Of the four additional fixture cases: **changed capabilities after a reconnect** can be raised (`session/open {image: "c4"}` after an e1 session). **Stale reply, readback mismatch and delayed APPLY cannot**: they need a firmware or transport fault the emulated image does not have, and inventing one would be a fixture, not emulation. They stay fixture-only. |
| C-13 | `state.revoked {reason, utc}`. `reason` is the firmware's own notice text: `REVOKED_TX`, `REVOKED_BIND`, `REVOKED_USB`, `REVOKED_LEASE`, and also `REVOKED_LINK`, `REVOKED_OPTION`, `REVOKED_SCOPE`, `REVOKED_AUTOBIND`, `REVOKED_DISARM`, `REVOKED_HELLO`; the GUI should show any `REVOKED_*` it does not know generically. After STOP CONTROL: `STOPPED`. A transaction cancelled by STOP before its commit point ends with error `REVOKED_STOP`; in emulated mode `apply` returns only after its readback, so STOP cannot fall inside one. The post-revocation readback is `state.effective` (for a radio bind `src: "RX00", bind_context: 2`); a transaction that was effective gets `transaction.revoked`. An open run is sealed `aborted` with `stop_reason: "revoked: <reason>"`. The backend never returns `final: "effective"` with `bind_context: 2` (that is a mismatch). |

## What keeps computer control alive, and what ends it (CF-22)

- **The firmware revokes after 2,000 ms without a valid line** while armed (`REVOKED_LINK`), and at the lease end (`REVOKED_LEASE`); either reverts to the EdgeTX preset through one restart.
- **The backend, not the browser, keeps the link alive**: while the computer holds control it sends `PING` every 500 ms of module time. In emulated mode module time advances with the wall clock at each request, in steps of at most 500 ms with a PING at every step; there is no background thread, so between requests the emulated module simply has not run yet. A hardware backend needs a real keepalive thread.
- **The browser closes:** nothing changes on the module. Control continues until the lease ends, STOP, or another revocation; an open run stays open until then and is sealed by that event (or by the next `session/open`). The GUI should send STOP CONTROL when the page is closed deliberately.
- **The backend stops:** no more PING, so the firmware revokes within 2,000 ms (`REVOKED_LINK`) and reverts; the module keeps transmitting the EdgeTX configuration (STOP CONTROL is not RF OFF). An open run is not sealed (its `.open.json` remains, never shown as sealed evidence).

## Changes after 75c3a4c (G-3)

All of these are additions; no field or code changed meaning.

| Where | Addition |
|---|---|
| `transaction.expected` | `row`, `order`, `a1_count`, `flags`, next to `src`, `digest`, `address`, `hops` and `bind_context` |
| `GET candidates`, each reference and user candidate | `derived`: `candidates.derived()` plus `rule_defaults` (the rule's own CRC, row, order and hops that an override replaces) and `ident_record` (the IDENT record the firmware logger writes) |
| `POST validate` | `derived` has the same two helpers |
| `GET capabilities` (with a session) | `authorization {run_sentence, placeholder: true, operational: false}`. The GUI labels the sentence a placeholder unless `operational` is `true` (C-3) |
| `transaction.revoked.reason` | also `STOPPED` and `RESTORED_BASELINE` (`backend/RUN_CONTINUITY.md`) |
| run records | `continuity {start_cfg, end_cfg, unbroken, why}`; `GET runs` lists unsealed runs (`sealed: false`) and unreadable records (`unreadable: true`, never complete) |
| `experiment/start` | `409 NOT_EFFECTIVE` when `CFG` now differs from the verified readback; `409 RUN_OPEN` while a run is open |
| `apply` refused with `BIND_ACTIVE` | the open run is not sealed: the firmware changed nothing. `state.bind_until_host_ms` and `state.host_ms` say when to retry |
| storage | every record is written whole (temporary file, then rename; a sealed record is linked in and never replaced). The GUI sets `WORKBENCH_DIR` to `<app folder>/workbench` unless it is set already |
| closing the page | the GUI sends `POST stop` when the page is closed or reloaded while the computer owns the module (CF-22) |

## The module link (G-5): serial mode, the authorization record and the gate

A real send needs three separate results, each refused on its own and named in the error's `kind` and `rule`:

| Result | Comes from | Refused as `kind` |
|---|---|---|
| capability | `candidates.py`, and the firmware's ceilings read from CAPS (`lm`, `lk`, `bw`) | `syntax` (for example a `bind_s` that is not a whole number) or `firmware_ceiling` |
| stage | the stage policy loaded at start (`hopdiag-ng/app/STAGE_POLICY_FORMAT.md`): it must say `inside` | `stage_policy`. `not_checked` (no policy) is refused too, as `STAGE_NOT_CHECKED` |
| authorization | the record (below) names the configuration, by its name in the plan, and allows the bind time | `session_authorization` |

**Opening.** `session/open {mode: "serial", port: "virtual"}` opens the link to the emulated module behind a virtual port. It answers `mode: "serial-virtual"` and `hardware: false`. Any other `port` is refused (`rule: real-port`), because this build opens no real port. `hardware` is `true` only with a real port open. Without a record, `serial` answers `403 HARDWARE_NOT_AUTHORIZED` (`kind: record`). No flag and no click replaces the record. `mode: "emulated"` needs no record and accepts every valid candidate and every bind from 1 to 30 s, as before.

**The record** (`rc-lab-authorization/1`, path given at start as `RC_LAB_AUTHORIZATION`):

```json
{"format": "rc-lab-authorization/1", "test": false, "issued_by": "...",
 "image_sha256": "<the image>", "fw": "<the fw= identity>",
 "session": {"id": "...", "not_after_utc": "2026-12-22T18:00:00Z"},
 "plan": {"path": "<relative to the record>", "sha256": "<of the plan file>"},
 "configurations": ["<names in the plan>"], "presets": ["<names in the plan>"], "bind_s": 5}
```

The whole record is refused (`kind: record`) when any of these holds:
- it can't be read;
- it names something the plan doesn't have;
- the plan's SHA-256 differs from the record's (checked when the record is loaded and again at every session open);
- it carries a value (address, hops, digest, identity, CRC, row, order, A1, flags, bind context, source, expected results), because values come only from the plan;
- it has expired;
- it is used a second time;
- it is a test record and a real port was asked for.

**Identity.** The module's `fw=` identity, and the image's SHA-256 where it is known, must equal the record's. This is checked at open and again before arming (`FW_MISMATCH`).

**The gate.** It runs before the first line of an apply goes to the module, again before APPLY, and again before a run starts. It compares the address, hops and digest of what would be sent with the named configurations' values in the plan. How the candidate was entered doesn't matter: a row override that gives a named configuration's values is that configuration. The transaction answers `authorized {configuration, stage}`. A refused request sends nothing.

**Limits, two kinds (J-19).**
- *Firmware ceilings:* in `capabilities.ceilings`, each with its source: `CAPS bw`, `CAPS lm`, `CAPS lk`. An image without `bw` reports "known from the contract, not read".
- *Session policy:* only from the record (`bind_s`) and the stage policy. A wider record or policy allows more, with no code change.

**Shown and recorded.**
- `capabilities.session_authorization` names the record's file, test flag, fw, session, end, configurations, bind time and the plan's SHA-256.
- A run record's `authorization_record` holds the record's SHA-256, file, test flag, session, the plan's SHA-256, the configuration's name and the stage result. Its `stage` holds the loaded stage policy's identity and SHA-256.

**The connection (G-5, part 2).** A serial session talks to the module through `hopdiag-ng/host/p51ctl_link.py` as it is at `933c493`, through `milestone-e/backend/module_link.py`:
- The transport is a virtual port. Bytes written go to the emulated module's USB input. Each read lets the emulated firmware run 10 ms and returns what it sent, with the firmware's clock as the link's clock.
- Open is `Link.open()`. It sends a fresh nonce, requires the echo (`nonce_verified`), and requires the record's `fw=` identity (a different identity is refused as `FW_MISMATCH`, `rule: fw`; a link that cannot open, as `LINK_OPEN_FAILED`).
- With no `image` given, both a serial and an emulated session use the final e1, `milestone-e-e3` (`fw=p51r2e3`, G-9), which echoes the nonce and reports `bw` in CAPS. A serial session ignores `WORKBENCH_FIRMWARE_ELF`: its image is the one a record is written for.
- Every command after open goes through `Link.command`: stale replies from an earlier connection are dropped, and unsolicited `REVOKED_*` lines are collected by the link and seal an open run exactly as in an emulated session.
- Closing a serial session goes through `Link.close()`. When a new open ends it, the backend sends STOP first whenever it holds control (armed, or an apply not finished), then seals the open run and closes the link (CF-38, LK-05).
- The transaction, continuity and evidence code is the same for both modes. Only the module object differs.

**Corrections after the U-8 review (CF-38).**
- *Order of the checks at open (LK-01, LK-06).* Everything that needs no module is checked before the port is touched: the plan's hash, the end time, a test record on a real port, a second use, and the image's SHA-256. A refusal there changes nothing: the earlier session, its control and its run stay as they were. Only the `fw=` identity needs the HELLO. Once these checks pass, the earlier session is ended completely (STOP if the backend holds control, run sealed, link closed). If the new open then fails, there is no session: `state` answers `connection: "closed"`.
- *Second use (LK-03).* A record counts as used by its file's SHA-256 and by its own session id together with its image, so the same record saved again in another layout is still refused.
- *End time (LK-02).* The record's end time is part of the gate before every send (arm, apply, restore) and before a run starts. STOP is never held back by it.
- *Port failure (LK-04).* When the port's read or write fails, the connection ends as for a lost connection: the open run is sealed as incomplete ("connection lost: the port failed"), `state` answers `connection: "lost"`, `stop` answers ownership `radio`, and every other request answers `409 CONNECTION_LOST`.
- *Firmware ceilings (LK-07).* The lease, the bind window and the watchdog come from CAPS (`lm`, `bw`, `lk`) and are refused as `kind: firmware_ceiling` with `rule` `lm` or `bw` (`LEASE_OVER_CEILING`, `BIND_OVER_CEILING`). `control.lease_max_s`, `control.bind_window_max_s` and `candidates.bind_window_max_s` show the same values as `ceilings`. A value that isn't a whole number of at least 1 stays `kind: syntax`. An image that reports no `lm` or `bw` gets 120 s and 30 s from the contract, and says so in `source`.
- *Record shape (LK-08).* `configurations` and `presets` must be lists of names; the plan path must be relative and inside the record's folder; a plan that isn't JSON, or a record of the wrong shape, is refused as `kind: record` before any port is opened.

## The module's real port (G-10)

The real port only takes the place of the virtual one (J-40). Beneath `Link` is the primary session's `SerialTransport` (`hopdiag-ng/host/p51ctl_link.py`), a plain adapter on pyserial; everything above it (the record, the gate, LK-01 to LK-08, continuity) is the same code as on the virtual port. The backend has no serial code of its own.

- **Choosing the port.** `GET ports` lists the operating system's serial ports from `irx4/ports.py`, with what each could be; it opens none (`opened: 0`). An entry marked "do not open" (a bootloader) has `choosable: false`; a port the Workbench or another workflow of this app holds says so in `in_use`. Nothing is preselected and nothing connects by itself: `session/open {mode: "serial", port: "<name>"}` opens exactly that port, exclusively. `port: "virtual"` stays the emulated module.
- **Refused by default.** A real port needs Joseph's record (`--authorization PATH` beside `--stage-policy`, or `RC_LAB_AUTHORIZATION`), valid, unused, for the accepted image (`e3`) and not marked test. A record marked test opens the virtual port only (`rule: real-port`). `GET authorization` says which record is loaded, checked as a whole; nothing is sent.
- **A port that can't be used** answers `409` with the adapter's code and plain words: `PORT_BUSY` (another program has it), `PORT_NOT_FOUND`, `PORT_LOST`, `PORT_TIMEOUT`. A port another workflow of this application may hold is `PORT_BUSY` too, and the app's other workflows refuse a port the Workbench holds.
- **The run sentence** on a real port names the aircraft state, the configuration, the candidate, the image (first 16 hex digits of the record's image SHA-256), the `fw=` identity and the bind time: "I authorize this aircraft-<state> run of configuration …".
- **The aircraft state** comes from the record's `aircraft_state` (a short lower-case word, for example `"off"`), or from the plan's `aircraft_state` when the record has none; both given and different is refused. A real port refuses a record that states none (`kind: record`, `rule: aircraft-state`); nothing is assumed. It sets the run sentence, the run step's title ("Run (aircraft <state>)") and the run's definition id (`aircraft-<state>-observation`), and the run record keeps it (`aircraft_state`). `capabilities.authorization` gives `aircraft_state` and `definition_id`. Emulated and virtual sessions keep the placeholder and "aircraft-off". `capabilities.authorization.run_sentence` gives it once the candidate is read back effective; `operational: true`. The backend refuses any other text. Emulated and virtual sessions keep the placeholder.
- **Keep-alive in real time.** While the backend has control of a real port, a thread sends `PING` every 0.4 s whether or not the page asks, and never `RENEW`: with the browser closed, control ends when the lease ends (`REVOKED_LEASE`, seen by the same thread). One request at a time uses the port; a `stop` request goes ahead of every request waiting.
- **One owner, clean handoff.** The port is freed at the end of a session, after a loss, after a refused opening and when the program ends (STOP first if the backend had control). `state.last_close` says how the last session on a real port ended. `port_freed` is true only when the serial object itself was closed, also after a failed read or write (PB-01), and false when closing it failed (then the port stays listed as held, and another program may get `PORT_BUSY` until the application ends). `stop_confirmed: false` means the module may stay under computer control until its own 2 s watchdog or its lease ends it, and the page says so.
- **STOP CONTROL is believed only when the module confirms it** (planner's `0030`, point 2). `stop` answers `stop_confirmed`. With `STOPPED` back: as before, `ownership: "radio"`, `revoked.reason: "STOPPED"`, the EdgeTX preset read back. Without it: `ownership: "unconfirmed"`, `effective: null`, `state.stop_unconfirmed` with the note to turn External RF off and press STOP CONTROL again; an effective transaction is revoked as `STOP_NOT_CONFIRMED` and an open run sealed as "STOP CONTROL: STOP not confirmed by the module". Nothing then keeps the module's 2 s link watchdog alive: the keep-alive pauses, and each `state` poll sends STOP again instead of STATUS. It ends when the module confirms STOP or reports a revocation itself (for example `REVOKED_LINK` from its watchdog). In the second case `state.stop_unconfirmed_ended` keeps saying that STOP was never confirmed and what ended control, until the next arm. STOP CONTROL stays available meanwhile; requests that need control answer `NOT_ARMED`.
- **No automatic resumption.** After a loss the run is sealed as interrupted, `effective` is `null`, and nothing is sent again; only a new `session/open` (new record, new nonce, new readback) continues.
- **Labels.** A real-port session answers `mode: "serial"`, `hardware: true`, with `capabilities.instrument.port`, `transport: "usb-serial"` and what the module reported (`fw=`); it never says that anything is validated on hardware. Emulated and virtual sessions are never marked hardware. The emulator's events are refused on a real port (`NOT_ON_HARDWARE`). The image line names its status (the final e1: accepted as software, in emulation) instead of "development, never flashed, not reviewed".
- **Evidence.** A real-port session writes every byte in both directions, with times, to `usb/<session>.jsonl` (one JSON object a line: `t_ms`, `dir`, `hex`, `text`). A run's part is copied beside its record as `runs/<run>.usb.jsonl`; the run record (`format: rc-lab-run/hardware`) names that file's SHA-256, the port, the record's and the plan's hashes. Every file is written as bytes, LF only, so each SHA-256 verifies outside the app on Windows as on Linux (CF-44).
- **Without the emulator.** The emulated module is loaded only when an emulated or virtual-port session is opened. A real-port session needs neither `unicorn` nor `nm`; asking for the emulated mode without them answers `503 EMULATOR_NOT_INSTALLED`, naming `requirements-emulator.txt` and the pip command (the emulator reads its symbols from the ELF; no `nm`).

**Not shown offline, not claimed:** real Windows COM behaviour, the USB driver, replugging, real reply times.
