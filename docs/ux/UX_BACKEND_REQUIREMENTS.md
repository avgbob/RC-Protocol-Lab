# Interface requests to the primary development session

None of these is implemented on the backend. Each is a request; the UI works without it today (fallback stated).

| ID | Request | Why | Current fallback |
|---|---|---|---|
| BR-1 | Persist the operator's transmitter configuration (`profile`, `stick_mode`, `channel_order`, `module`, per-control `{stick, axis}` mapping) in the Collection setup, and copy it into each session's `operator.jsonl` header. | The physical control the operator moved is part of the evidence; it is currently only in browser `localStorage`. | `localStorage["upl-tx-<collection>"]`; card says "Stored in this browser". |
| BR-2 | Have the engine emit a structured action with each prompt (`{control, kind, position, presses, capture_seconds}`) next to the text in `runner.prompt`. | The UI derives it by parsing phase ids and one regex (trim presses). A fixture test catches wording drift, but structure is sturdier. | Phase-id parsing, pinned by `engine_prompts.json` + `test_guidance_units.js`. |
| BR-3 | Expose a firmware-confirmed control state for the P51 control runner (e.g. last STATUS readback: RF on/off, authorization, watchdog armed) in `/api/p51/control`. | The UI can show only "host runner active"; requested vs confirmed must stay distinct. | Status text says it reports the host process and points to the runner log. |
| BR-4 | Replace `window.prompt()` typed approvals with an in-page dialog that still requires the exact phrase (server still verifies it). | Modal browser prompts are unstyled, can be suppressed, and hide context. No change to what must be typed. | Unchanged `prompt()`. |
| BR-5 | Decide whether event-driven progression is wanted for XN297 guided steps (advance when `movement()` reports changed bytes). | Would reduce operator timing variability; it changes experiment semantics, so it is not a UI decision. | Not implemented. |
| BR-6 | An endpoint to append UI cue-log records (instruction shown, cue requested, operator press, with `t_ui_ms` and the clock note) to the session. | Lets later analysis see presentation times, clearly labelled as unsynchronised. | Download as JSON from focus/practice. |
| BR-7 | Include `hopdiag-ng/app/ux/` in `tools/build_gui_review.py` verification and the contributor package exclusions review. | New static assets. `copytree` of `app/` already picks them up; confirm the manifest/test expectations. | Not changed. |
