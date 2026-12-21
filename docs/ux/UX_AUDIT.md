# UX audit — Unified Protocol Lab GUI

Branch `design/unified-protocol-lab-ux`, based on `claude/unified-protocol-lab-takeover` @ `6b8398a`
(which contains `codex/unified-protocol-lab-gui` @ `3a9b200`). Audit date 2026-12-21.

Method: the real application (`hopdiag-ng/app/hdng_app.py`) was launched against an empty Collections
root and driven in headless Chromium by `tools/ux/capture_screens.py`: create a Collection, run the
built-in simulated transmitter session through every operator prompt, then visit every route at
1366×768 and 1920×1080 in light and dark schemes. No serial port was opened. Baseline screenshots:
`docs/ux/before/` (31 images, `manifest.json`). Source was read alongside, not instead of, the running app.

Not covered by screenshots (need hardware or a second process): the contributor recorder
(`recorder.html`, served only with `--contributor`), the live P51 recorder/control status lines while
running, the USB recovery prompt (`r.recovery`). Their prompts are inventoried from source below.

## Screens and what the operator is trying to do

| Screen | Route | Operator goal |
|---|---|---|
| Collections home | `#/` | open or create an investigation |
| Collection | `#/c/<id>` | describe the transmitter, start a capture session, import dumps, see readiness |
| New session wizard | inline in Collection | choose source (sim / IRX4 / MPM-v2 / corpus), confirm receive-only checklist |
| Running session | `#/run` | follow physical prompts, answer Done/Skip, watch progress |
| Session results | `#/c/<id>/s/<sid>` | read findings, hypotheses, next captures, export |
| Capabilities | `#/caps` | what the instrument can/cannot do |
| Hardware check | `#/hw` | identify ports and firmware without sending |
| Guided experiment | `#/experiment/<id>` | run the P51 A1→control passive transition study (live or simulated A0) |
| P51 R2 workflow | `/p51` | step plan D1–D4/A0, read-only USB recording, bench-only A0 computer control, fixture replay |

## Prioritized findings register

Priority: **P0** safety/evidence integrity · **P1** blocks or misleads a workflow · **P2** efficiency/clarity · **P3** polish.
Status: `fixed` (this branch), `partial`, `open` (needs backend or coordination; see `UX_BACKEND_REQUIREMENTS.md`).

| ID | P | Screen | Finding | Evidence | Status |
|---|---|---|---|---|---|
| UX-01 | P0 | global header | Header badge and home banner say **RECEIVE-ONLY … cannot transmit, bind, replay or control a model**, but the header nav links to `/p51`, whose "Experimental computer control · aircraft-off A0" section can authorize A0 bind RF. An operator can reasonably believe nothing in this window transmits. | `before/light-1366x768-01-home.png`, `…-06-p51-workflow.png` | fixed — claim scoped to "Sessions RECEIVE-ONLY"; after merging takeover `b244232` the P51_CTRL_1 path is disabled (TAKEOVER-D2), so `/p51` now says "RF control disabled" in its header, consistent with the disabled button |
| UX-02 | P0 | `/p51` | Emergency RF stop is a small grey disabled-looking button beside "Authorize…", styled like an ordinary secondary action, and scrolls away with the page. | `…-06-p51-workflow.png` | fixed — persistent stop bar appears whenever `/api/p51/control` reports a running runner (also after a page reload); distinct shape/label. Currently dormant because the path is disabled upstream |
| UX-03 | P0 | running session | "Stop and keep results" wraps onto its own row under the title at 1366 px and sits far from the prompt; "Pause" is top-right. Stop location changes with viewport. | `00-operator-prompt.png` | fixed — fixed action bar order: prompt actions, then Pause, then Stop |
| UX-04 | P1 | running session | Physical-action prompts are one sentence of prose ("Move the AILERON stick all the way to the RIGHT (end of its travel), and hold it there until the next instruction.  [State now: …]"). The operator holding a transmitter must read ~30 words at desk distance; the control, direction and hold are not separable at a glance. | `00-operator-prompt.png`, `engine.py:move_prompt` | fixed — structured action card + transmitter graphic + focus mode; prose kept beneath as the authoritative text |
| UX-05 | P1 | running session | The prompt does not say which **physical** stick moves. The engine names logical functions (aileron, elevator) and the mapping depends on stick mode, which the app never asks for. | `engine.py:control_name` | fixed (front end) — stick mode/profile declared per Collection; directional graphic withheld until declared. Persisting it with the evidence is a backend request (BR-1) |
| UX-06 | P1 | running session | "Operator state" tile shows internal phase ids (`tx_off`, `link_ail_right`). | `00-operator-prompt.png` | fixed — plain label; id kept in a tooltip/detail |
| UX-07 | P1 | `/p51`, guided experiment | Approvals use `window.prompt()` asking the operator to **type a sentence exactly**. The browser dialog is modal, unstyled, can't show the port in context, has no validation feedback, and is suppressed by some browsers after repeated use. | source `p51.html`, `ui.html:hwView` | open — the exact-text authorization is a safety requirement owned by the primary session; proposal in BR-4 keeps the exact phrase but renders it in an in-page dialog with live match feedback |
| UX-08 | P1 | guided experiment | The live-capture panel prints `JSON.stringify(inst.chips)`, `JSON.stringify(z.requested)` etc. to operators. | source `ui.html:experimentView`, simulator panel | fixed — key/value rendering; raw JSON under "Technical details" |
| UX-09 | P1 | guided experiment | Eight phase buttons are always rendered, most disabled; the one valid next action is not distinguished. | source `ui.html:refresh` | fixed — enabled next action is primary; others secondary |
| UX-10 | P1 | guided experiment | Step operator text ("Leave both on, sticks at rest, for 15 s after the aircraft responds; then press Stop.") is joined into one paragraph. Timed hold depends on a human-observed event. | `p51_transition_capture.experiment.json` | fixed — rendered as numbered steps; the 15 s is shown as an operator-timed hold with an elapsed counter that starts on the operator's own tap and is labelled *operator-timed* |
| UX-11 | P1 | `/p51` | Separate visual language (dark navy header, different buttons, lowercase "start/skip", no app nav, no dark theme). Two products in one window. | `…-06-p51-workflow.png` | fixed — shares tokens/header; dark theme |
| UX-12 | P1 | `/p51` | Step cards show `State: not_started` (raw enum) and all transition buttons in identical style. Operator instructions name EdgeTX values ("Select RX08, option 0") with no indication of where in the radio. | same | fixed — state badges; EdgeTX settings as a structured settings checklist (RX number, Option) |
| UX-13 | P2 | all | `main.focus()` after each route draws a 3 px amber focus ring round the whole page in Chromium (`:focus-visible` matches programmatic focus with no prior pointer). Looks like an error state. | every `before/*` page | fixed — `main:focus{outline:none}` while keeping focus management for screen readers |
| UX-14 | P2 | header | At 1366 px the version text wraps onto a second header line; the header grows to 76 px. | `00-operator-prompt.png` | fixed |
| UX-15 | P2 | collection | Setup with no controls declared shows no prompt to declare them, yet the checklist later says "(name the controls of this collection)" as if it were a step name. | `…-02-collection.png` | fixed — empty state in Setup; checklist text unchanged (engine-owned) |
| UX-16 | P2 | session results | 7,000 px page; findings, hypotheses and planner details at equal weight; no in-page navigation. | `…-07-session-results.png` | partial — sticky section index; content unchanged |
| UX-17 | P2 | all | Status shown by colour pill only in several places (`finished`, `missing`, `done`). | various | fixed — status component with icon glyph + text |
| UX-18 | P2 | hardware check | Port identification approval also via `prompt()` (see UX-07). | source | open (BR-4) |
| UX-19 | P2 | running session | No audible cue for a new prompt; operator facing the aircraft must watch the screen. | — | fixed — optional cues (default off), mute, volume, preview, visual-only |
| UX-20 | P3 | home | First-run empty state is good; "Try it with a simulated transmitter" is the only primary action and is visually equal to "Create collection". | `00-first-run-empty.png` | unchanged (acceptable) |
| UX-21 | P2 | all | No requested-vs-confirmed distinction in the P51 control status line ("Controlled experiment running") — it reports the host runner's process state, not firmware confirmation. | source `p51.html:controlPoll` | partial — label changed to "host runner active (firmware state: see log)"; true confirmed-state display needs BR-3 |
| UX-23 | P1 | `/p51` | (found after merging takeover `b244232`) The superseded A0 button is rendered disabled and labelled "(unavailable)", but `controlPoll()` sets `disabled = s.running`, so after load it becomes clickable. The server still refuses (`HDNG_ENABLE_SUPERSEDED_P51_CTRL1` unset), so there is no RF risk, but the UI contradicts its own label. | `p51.html:controlPoll` | fixed — never re-enabled by polling; reported to the primary session in `CURRENT_HANDOFF.md` |
| UX-22 | P1 | running session | No pause between "Done" and the next prompt: the next prompt replaces the card instantly with no transition, so a fast double-press answers two prompts. | source `drawRun` | fixed — 600 ms re-arm on Done/Skip after a prompt change (presentation only; no timing claims) |

## Timing-integrity observations (section 9 of the assignment)

* The engine's physical prompts are **event-driven**: a prompt waits for Done; there is no scheduled hold
  duration in the engine. Hold "until the next instruction" is the actual protocol. Adding a countdown would
  change experiment semantics, so focus mode shows an **elapsed** counter labelled "time since prompt shown
  (browser clock)", never a target.
* The only numeric operator timings in an experiment definition are free text in
  `p51_transition_capture.experiment.json` (`15 s`, `10 s` after the aircraft responds). They start on a
  human observation. They are presented as operator-timed holds; they are not converted into automated countdowns.
* No input telemetry from the operator's transmitter is available to the GUI (stock transmitter is
  independent; the Q X7 path has no stick telemetry in Protocol 1). Nothing in the UI may say a movement was
  detected. The transmitter graphic is always captioned **REQUESTED POSITION — not measured**.
* Browser `performance.now()` is used for UI cue records; these are explicitly "UI presentation clock,
  not synchronised with capture or firmware clocks". See `OPERATOR_GUIDANCE_SPEC.md`.

## Operator prompt inventory

Source of truth for every operator-facing physical instruction, and the treatment chosen.

| Source | Prompt (abridged) | Kind | Treatment |
|---|---|---|---|
| `engine.py:436` | Baseline: switch the TRANSMITTER OFF and the aircraft OFF | power | power-state card (TX / aircraft icons with ON/OFF text) |
| `engine.py` tx_on/startup/rx_only/final_off | Transmitter ON/aircraft OFF; power aircraft and bind; TX OFF aircraft ON | power + bind | power-state card; "bind as usual" stays text (stock binding is transmitter-specific) |
| `engine.py:move_prompt` (`link_<ctl>_<pos>`) | Move the X stick to POS and hold until the next instruction | stick | transmitter graphic + action card + focus mode; hold = until next instruction |
| `engine.py:1291` link_rest | All controls back to rest | stick baseline | graphic showing all sticks at rest (throttle low) |
| `engine.py:action_prompt` momentary / switch3 | Press X / Move switch X to … | switch/button | switch graphic when the control maps to a profile switch; else text card |
| `engine.py:1188` offer_<ctl> | Optional: … Record it, or press Skip | optional step | action card with explicit "optional" tag |
| `runner.py` recovery | Module not answering … Retry | error | error card (what happened / what is kept / next) |
| `p51_workflow.py` D1–D4, A0 | Select RXnn, option n in EdgeTX; start recorder before enabling External RF; power aircraft … | radio settings + sequence | EdgeTX settings checklist + numbered sequence; Q X7 profile identifies External RF module |
| `p51.html` record/control | type-exact approval via `prompt()` | authorization | unchanged behaviour (UX-07, BR-4) |
| `p51_transition…json` A/B/D operator | Transmitter OFF … Press Record … power on in order … 15 s … Stop | sequence + operator-timed hold | numbered steps; operator-timed hold with elapsed counter |
| `ui.html` wizard checklists | firmware double-flash, internal RF off, propellers removed | safety checklist | unchanged content; grouped as a checklist component |
| `recorder.html` (contributor) | contributor steps | sequence | not modified in this pass (owned by contributor package; separate acceptance bar) |

## Rejected approaches

* **Countdown-driven holds for engine prompts** — would impose timing the engine does not define (§7 "do not
  change timing"). Rejected in favour of elapsed display.
* **Detecting stick movement from captures to auto-advance** — the capture analysis is post-hoc and the
  engine owns progression; inferring live input would invent a capability (§9). Logged as BR-5 for the
  primary session to decide.
* **A photo-based transmitter illustration** — not scalable, cannot animate per control, and licensing of
  product photos is unclear. A schematic SVG built from the published layout was chosen.
* **A new front-end framework** — the app is two hand-written HTML files with no build; the components are
  plain ES modules served from `app/ux/`.
