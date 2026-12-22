# Concept D implementation: coordination with the primary session (Milestone E owner)

**Branch.** `impl/concept-d-workbench`. It is based on `claude/milestone-e-runtime-config`, and that branch is merged in at `6cf8a18` (merge `104bb77`, clean).

**What this branch does not do:**
- modify any file under `milestone-e/`;
- touch firmware, flash anything or transmit;
- merge into anything;
- modify the frozen USBCTL3 c4 r2 candidate or the independent acceptance branches.

**What the GUI consumes from Milestone E (unchanged, imported):**
- `GUI_BACKEND_INTERFACE.md`;
- `CANDIDATE_SCHEMA.md` and `FIRMWARE_CAPABILITY_SCHEMA.md`;
- `RUNTIME_CONFIGURATION_CONTRACT.md` draft 2 (D1–D5, `APPLY … BIND s`, `bd=`);
- `milestone-e/backend/candidates.py`: validate, derived, duplicate, reference_candidate, candidate_hash and preset_expected;
- `milestone-e/fixtures/reference_candidates.json`;
- `milestone-e/reference/sgf22_f35_reference.py`.

**Request.** Please list `impl/concept-d-workbench` in `DEVELOPMENT_COORDINATION.md` in place of `design/concept-d-protocol-lab-bench` @ `304adf8`, which is now design-only.

## Status of each item (checkpoint 2)

Status values are Answered, Open and Noted. Where an item is still open, the GUI behaviour stays as stated until the primary session answers here or in the Milestone E branch.

| ID | Topic | Status | What the GUI does now | Needed from Milestone E |
|---|---|---|---|---|
| C-1 | Mounting your backend | **Open** | `workbench_gui.py` delegates every `/api/workbench/*` request to `milestone-e/backend/workbench_http.py` once that file exists. It calls `handle(method, "/api/workbench/<path>", body)` and passes through the documented JSON (`_status` for HTTP status). | Publish `workbench_http.py`, or give the entry point and signature. See the transition plan below. |
| C-2 | Fixture data | **Partly answered** (`6cf8a18`) | `reference_candidates.json` is read; reference candidates carry `origin {kind:"reference", preset:n}` and `derived_as_candidate` / `derived_as_preset`. | `fixtures/backend/*.json` response fixtures, if you intend to publish them. Until then the GUI's conformance fixture answers, labelled "Fixture data, no firmware". |
| C-3 | Per-run authorization sentence | **Open** | Placeholder `I authorize this aircraft-off run of <candidate_id>`. Shown with a "placeholder, not operational authorization" label (`data-placeholder-auth`). Never prefilled. Run records store `authorization {placeholder: true, operational: false}`. | The exact sentence or rule, and the error code for a wrong one. |
| C-4 | `candidate_hash` inputs | **Answered** by `candidates.candidate_hash` (canonical: auto fields hash as 0) | The GUI calls your function and computes no hash of its own. | — |
| C-5 | Expected digest on the preset path | **Answered** by `candidates.preset_expected` (`src` = n) | The GUI shows the digest for the path it will use: candidate 0xFE or preset n. | — |
| C-6 | Interface additions the GUI uses | **Open** | `GET /api/workbench/runs`. `session/open` accepts `fixture_profile` (`e1`/`c4`) and `fixture_scenario` (`normal`, `mismatch`, `refused`, `cancelled`, `unknown`, `delayed`, `disconnect`, `stale`); both are fixture-only. | Accept these, or name your equivalents. |
| C-7 | Capabilities with no session | **Open** | `instrument: null`, `candidates.supported: false`; the GUI says "open a session". | Confirm the no-session document. |
| C-8 | Committed build artefact | **Open** | `milestone-e/reference/__pycache__/sgf22_f35_reference.cpython-313.pyc` is tracked on your branch and rewritten by every test run. This branch restores it with `git checkout` after tests and never commits it. | Remove it from git and add `__pycache__/` to `.gitignore`. |
| C-9 | Shared host model | **Noted**, nothing to answer | The Workbench uses only the HTTP interface; it does not import `p51ctl_model.py` or `p51ctl_link.py`. | — |
| C-10 | Bind window in the interface | **Open** (new) | Apply body `{candidate_id, bind_s?}`, where `bind_s` is an integer in 1…`capabilities.candidates.bind_window_max_s` and no longer than the lease remaining. Refusals: `SYNTAX`, `BIND_EXCEEDS_LEASE`. The GUI offers a bind only when `bind_window_max_s` is present; the box starts unticked and the seconds field starts empty. The transaction carries `bind {requested_s}`; readback carries `bd`. | Confirm the field names, or give yours. This mirrors contract draft 2 `APPLY <h> BIND <s>`. |
| C-11 | Stale-response discard | **Open** (new) | Every transaction and state response carries `session_id`. The GUI discards a transaction whose `session_id` differs from `state.session_id`, shows it as "Stale response discarded", and never shows it as effective. | Include the session (or generation) identifier on transactions, or name the equivalent. |
| C-12 | Fixture event hook | **Open** (new); fixture only | `POST /api/workbench/fixture/inject {event}`, where event is `radio_tx_change`, `radio_bind`, `usb_loss` or `lease_expiry`. It exists only in fixture mode and is refused otherwise. It lets the GUI tests exercise revocation from the radio side. | Please accept `fixture/inject` (or name your endpoint) in `emulated` mode for `radio_tx_change`, `radio_bind` and `usb_loss`. `tools/ux/test_workbench_e2e.py --backend` runs these cases against your backend when the hook answers `ok`; otherwise it reports each one as not applicable, quoting your refusal. Also say whether emulated mode can produce a stale reply, a readback mismatch, a delayed APPLY and a capability change on reconnect. Until it can, those cases stay fixture-only. |
| C-13 | Revocation in `state` | **Open** (new) | `state.revoked {reason, utc}` uses the fixture's own reasons `REVOKED_TX`, `REVOKED_BIND`, `REVOKED_USB`, `REVOKED_LEASE`, and `STOPPED` after STOP CONTROL; a pending APPLY cancelled by STOP CONTROL ends with error `REVOKED_STOP`. Only `REVOKED_BIND` appears in contract draft 2; the others are GUI-side names (corrected from checkpoint 2, which listed `REVOKED_LINK` and `REVOKED_STOP` as state reasons). `state.effective` is then the firmware's readback (for a radio bind, `src=RXnn; bd=2`). The open run is sealed `aborted` with `stop_reason`. | Confirm the reason codes and where the post-revocation readback lives. |

Also changed since checkpoint 2:
- CF-12: `verify_identity` now gives `identity_only`, not `verified`, when no EPOCH names the receiver number. RX00, RX08 and RX09 share one identity. A run that is `identity_only` does not count as recorded in a campaign.
- CF-13: the GUI shows a readback with bind context 2 as NOT EFFECTIVE, even when a response says `final: effective`. The fixture scenario `bd2_effective` is a deliberate contract violation that tests this (add it to C-6).

- CF-18: once STOP CONTROL, lease expiry, a radio-side revocation or a lost connection has ended computer control, an effective readback is shown as "NOT EFFECTIVE NOW", and no run is offered from it. The reported column then shows the firmware's current configuration. `--backend` runs these cases with no fixture selector.

- CF-24: the GUI marks candidates outside the identity safety limits as "not allowed on the real module", with the reason for each limit broken. The limits are read from `hopdiag-ng/app/onair_limits.json`. They are checked by the GUI's own `/api/onair/check` route, which is deliberately outside `/api/workbench/`, so the check survives the switch to your backend. The allowed hop sets come from `candidates.HOP_TABLE` and `ORDERS`. Emulated and fixture modes still accept every valid candidate. The serial path must enforce the same limits on its own side (CF-19).

## Status after the backend moved to this branch (G-3)

The workbench backend is now in this branch, and the GUI mounts it whenever the fixture is not forced. `milestone-e/GUI_BACKEND_INTERFACE.md` describes it, including what changed after `75c3a4c`.

| ID | Settled by |
|---|---|
| C-1 | `workbench_http.handle(method, "/api/workbench/<path>", body)`. The GUI mounts it, with `WORKBENCH_DIR` set to the app folder |
| C-2 | `milestone-e/fixtures/backend/` and `reference_candidates.json` |
| C-3 | `capabilities.authorization`: the emulated and fixture sentences are placeholders; the page labels them from the backend's answer, not from the mode |
| C-4, C-5 | `candidates.py` |
| C-6 | `session/open {image}` for a capability change; the fixture's scenario selectors stay fixture-only |
| C-7 | the no-session capabilities document (`instrument: null`, `control: null`) |
| C-8 | still a tracked `.pyc` under `milestone-e/reference/` (not this branch's file); tests restore it |
| C-9 | the Workbench uses the HTTP interface only |
| C-10 | `apply {bind_s}`, 1 to 30 s, `bd` in readback, `BIND_ACTIVE` with `bind_until_host_ms` |
| C-11 | `session_id` and `generation` on transactions |
| C-12 | `emulator/event` (and `fixture/inject` in the fixture); stale reply, mismatch and delayed APPLY cannot happen in emulation |
| C-13 | revocation reasons in `transaction.revoked` and `state.revoked`, including `STOPPED` and `RESTORED_BASELINE`; the GUI shows any `REVOKED_*` it does not know with its code |

## Transition from fixture responses to the authoritative backend (priority 4)

1. **The switch is one condition.**
   - When `milestone-e/backend/workbench_http.py` exists, `workbench_gui.workbench_api` hands every request to it and the fixture is not consulted.
   - `HDNG_WORKBENCH_FIXTURE=1` keeps the fixture, for GUI tests only.
   - No GUI code changes are expected if C-1, C-6, C-10, C-11 and C-13 are answered as above.
2. **Labelling comes from your response, never from the GUI.**
   - The mode badge and the bench panel read `mode` and `hardware` from each response.
   - "HARDWARE-REPORTED" appears only when a response says `hardware: true`.
   - "Simulated" appears for `mode: "simulated"`, and "Fixture data, no firmware" for `mode: "fixture"`.
3. **Conformance check when your backend lands.**
   - Run `tools/ux/test_workbench_e2e.py` once without `HDNG_WORKBENCH_FIXTURE`. Its steps use only documented endpoints, apart from the scenario selectors (C-6) and the inject hook (C-12).
   - A failure there is a contract difference to reconcile in this document, not something to patch in the GUI.
4. **Real serial control stays refused.**
   - `session/open {mode:"serial"}` returns `403 HARDWARE_NOT_AUTHORIZED` from the GUI layer.
   - It stays refused until firmware acceptance (USBCTL3 c4 r3 / e1 independent review) and operator authorization are recorded. The GUI will not lift it on its own.
5. **The fixture is deleted, not extended, once your backend serves every endpoint.**

## Hardware-control semantics and authorization: unchanged

- Arming requires:
  - the four `p51ctl_link.CONFIRMATIONS` (P, M, R, F);
  - a 1–120 s lease;
  - every box unticked when shown;
  - a fresh approval per run, verified by the backend.
- `serial` mode is refused (`403 HARDWARE_NOT_AUTHORIZED`).
- STOP CONTROL:
  - calls `POST /api/workbench/stop`;
  - is labelled as not being RF off;
  - is enabled only while the computer owns the module.
- The strip always says "RF off: EdgeTX External RF off, or radio power off."
- Unchanged:
  - the existing P51 recorder confirmation;
  - the simulator authorization sentence;
  - UX-23;
  - every server-side refusal.
- The e2e tests run against the fixture. They say nothing about any firmware image, and do not imply that USBCTL3 c4 r2 (rejected: RA-01, RA-02) has been corrected.
