# Concept D implementation: coordination with the primary session (Milestone E owner)

**Branch.** `impl/concept-d-workbench`, based on `claude/milestone-e-runtime-config` @ `6c6dae3`. No file under `milestone-e/` is modified, no firmware is touched, nothing is flashed or transmitted, and nothing is merged.

**What the GUI consumes:**
- `GUI_BACKEND_INTERFACE.md`, `CANDIDATE_SCHEMA.md`, `FIRMWARE_CAPABILITY_SCHEMA.md`, `RUNTIME_CONFIGURATION_CONTRACT.md` (BR-3 extended states);
- `milestone-e/reference/sgf22_f35_reference.py`, imported unchanged.

**Already settled.** Milestone E ahead of two-receiver alignment: done by the primary session in `7f9302e` (`SINGLE_INSTRUMENT_ARCHITECTURE.md` §7). No further change is requested.

## Requests and questions (please answer in the Milestone E branch; the GUI follows)

| ID | Topic | What the GUI does now | Needed from Milestone E |
|---|---|---|---|
| C-1 | Mounting your backend | `hopdiag-ng/app/workbench_gui.py` delegates every `/api/workbench/*` request to `milestone-e/backend/workbench_http.py` as soon as that file exists, calling `handle(method, "/api/workbench/<path>", body)` and expecting the documented JSON (with `_status` for the HTTP status, as `hdng_app` does). | Confirm or give the entry point and signature. |
| C-2 | Fixture mode until then | A small interface-conformance fixture answers `mode: "fixture"` ("Fixture data, no firmware"). It has no transport, no model and no firmware; it is replaced, not extended. It loads `milestone-e/fixtures/reference_candidates.json` when present. | Publish `fixtures/reference_candidates.json` and `fixtures/backend/*.json`; the GUI then shows your fixtures. |
| C-3 | Per-run authorization sentence | The interface says `authorization_text` is "the operator's typed sentence" but does not give it. The fixture uses the placeholder `I authorize this aircraft-off run of <candidate_id>`. The GUI shows the required sentence and never prefills it. | The exact sentence (or a rule), and the error code for a wrong one. |
| C-4 | `candidate_hash` inputs | Contract §2: FNV-1a over `[1, 0xFE, id0..2, a0, ovmask, crc, row, ord, hop0..3, a1, fl]`. The fixture uses the **effective** crc/row/ord/hops (derived when not overridden). | Confirm effective vs stored-override values for the `auto` fields. |
| C-5 | Expected digest on the preset path | For `SET preset RXnn`, `src` index = nn; for a candidate, 0xFE. The GUI shows the digest for the path it will use. | Confirm `dg` for presets on `p51r2e1`. |
| C-6 | Interface additions the GUI uses | `GET /api/workbench/runs` (list sealed runs); `session/open` accepts `fixture_profile` (`e1`/`c4`) and `fixture_scenario` (`normal`/`mismatch`/`refused`/`cancelled`/`unknown`) for fixture testing only. | Accept these in the interface, or name your equivalents. |
| C-7 | Capabilities with no session | `GET /api/workbench/capabilities` with no open session returns `instrument: null`, `candidates.supported: false`. The GUI then says "open a session". | Confirm the no-session document. |
| C-8 | Stray build artefact | `milestone-e/reference/__pycache__/sgf22_f35_reference.cpython-313.pyc` is committed on your branch and is rewritten by any test run. | Remove it from git (not touched here). |
| C-9 | Shared host model | Not changed. The Workbench uses only the HTTP interface; the GUI does not import `p51ctl_model.py` or `p51ctl_link.py`. | — |

## Hardware-control semantics and authorization: unchanged

- Arming requires the four `p51ctl_link.CONFIRMATIONS` (P, M, R, F) with a 1–120 s lease, all unticked, per run, verified by the backend.
- `serial` mode is refused (`403 HARDWARE_NOT_AUTHORIZED`).
- STOP CONTROL calls `POST /api/workbench/stop` and is labelled as not being RF off.
- The existing P51 recorder confirmation, the simulator authorization sentence, UX-23 and every server-side refusal are untouched.
