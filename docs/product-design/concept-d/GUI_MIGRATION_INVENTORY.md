# GUI migration inventory

The working application is the foundation; Concept D is the direction. Components are evolved in place, not rebuilt from the prototype.

## 1. Sources and their ancestry (checked with `git merge-base --is-ancestor`)

| Source | Head | Relationship to the current application |
|---|---|---|
| **Current application**: `claude/unified-protocol-lab-takeover` | `d1b3e9a` | The functional foundation. `hopdiag-ng/app` is unchanged since `fca1a7d` |
| **`design/unified-protocol-lab-ux`** | `b8d0cd6` | **Fully merged.** `b8d0cd6` is an ancestor of the takeover, `fca1a7d`, the alignment branch `b5339e6` and `claude/gui-refinement`. Since then the takeover has only *added* to it: log analysis, hosted tests, the BR-1 persist hook in `guidance.js`, BR-3 in the simulator panel, and BR-7 build-list changes. Its docs (`docs/ux/*`) are identical in the takeover. **Nothing from this branch needs merging.** Its specifications are what the migration must preserve |
| **`claude/gui-refinement`** | `05154c5` | Built on the alignment branch `b5339e6`, which is **not** in the takeover. It changes 5 files (+110/−33). Its alignment part depends on code whose candidate has **failed independent acceptance** |

So "migrating the UX branch" means *keeping its guarantees while the shell changes*, not copying code. Only gui-refinement contains code not yet in the application.

## 2. Status of the UX branch's backend requests (verified at `d1b3e9a`)

| Request | Status | Evidence |
|---|---|---|
| **BR-1** persist transmitter configuration with the evidence | **Done in the takeover.** `POST /api/collections/<id>/transmitter` (`hdng_app.py:390`, `set_transmitter`), with `UPL.guide.persist` in `ui.html:377` | `guidance.js` comment: "recorded with the Collection … session.json snapshots it". `docs/ux/UX_BACKEND_REQUIREMENTS.md` still says "None implemented": **stale doc** |
| BR-2 structured action from the engine | open | phase-id parsing, pinned by `engine_prompts.json` |
| **BR-3** firmware-confirmed control state | **Done for protocol 1** (simulator panel "Apply state: confirmed", `p51ctl_link.control_state`; asserted in `tools/test_gui_browser.py`). The old `/api/p51/control` runner is superseded, disabled (UX-23) and not extended | Concept D makes BR-3 the core of the Workbench and adds the `IDENT` identity check |
| BR-4 in-page approval dialog | open (`prompt()` on 3 lines of `p51.html` and 3 of `ui.html`) | Concept D dialog follows the UX branch §7 rule: same server-verified texts, no prefill, per run, merged only with primary-session agreement |
| BR-5 event-driven progression | open (an experiment-semantics decision) | — |
| BR-6 cue-log endpoint | open (JSON download today) | — |
| **BR-7** review package includes `app/ux` | **Verified now.** `tools/build_gui_review.py` at `d1b3e9a` → `dist/RC-Protocol-Lab-GUI-review.zip` 16,428,793 B, sha256 `d5f81def…5063`. `tools/test_extracted_gui_package.py`: *extracted package passed: 2318 authenticated files*; browser replay passed. The zip holds all 9 `hopdiag-ng/app/ux/` files | Gap: the extracted-package test does not assert the `ux/` files by name; add it (REGRESSION_PRESERVATION_PLAN T-6) |

## 3. Component inventory: reuse, adapt, replace

### Reuse unchanged (proved: the Concept D prototype loads them byte-for-byte, `concept-d/vendor/SOURCE.txt`)

| Component | File | Why unchanged |
|---|---|---|
| Transmitter profiles (Q X7, generic), stick modes 1–4, channel order kept separate | `ux/transmitter.js` | Sourced facts; unit-tested invariants (channel order never picks a stick) |
| Structured instructions `upl-instr/1` | `ux/instructions.js` | Concept D extends the schema additively (EXPERIMENT_WORKBENCH §7) |
| Guidance card, focus mode, 600 ms re-arm guard, audio cues, cue log, stable focus | `ux/guidance.js` | Renders inside Concept D panels as is (Learn and Workbench screenshots) |
| Practice page | `ux/guide.html` | The foundation of Learn. It makes no API calls (workflow-tested) |
| Protocol-1 host layer, BR-3 states, P/M/R/F | `host/p51ctl_link.py`, `p51ctl_experiment.py`, `app/control_sim_job.py` | The Workbench drives these; the prototype's `MockModule` is a design stand-in only |
| P51 analysis and verdicts | `p51_decide.py` (via `p51_workflow.py`) | Results page shows its verdicts and caveats verbatim |
| Server-side refusals and authorization checks | `hdng_app.py` | Unchanged; the UI never relaxes them |
| Static asset whitelist, `/ux/*` routes | `hdng_app.py` | Add Concept D files to the whitelist |

### Adapt (same behaviour, Concept D presentation)

| Component | Today | Concept D |
|---|---|---|
| Tokens / themes | `ux/tokens.css` (`--upl-*`, light/dark follow OS + `data-theme`) | Keep the file. Add the Concept D values (A dark default, C-style light) as a theme set; status classes `.st-*` map 1:1 to `.st.*`. Dark default with a per-user switch (owner decision) |
| App bar ×3 (`ui.html`, `p51.html`, `guide.html`) | three headers | one Concept D top bar + boundary strip + labelled collapsible nav; persistent STOP CONTROL |
| Guided experiment page | requested/effective, numbered steps, simulator panel with BR-3 | becomes the Workbench pipeline; requested-vs-reported table; `IDENT` check |
| P51 workflow page | step cards; read-only recorder; disabled control section; replay; analysis | steps → Experiments queue (run type A); recorder → Live capture; analysis → Results; disabled control stays disabled and visible (UX-23) |
| Running session (`runView`/`drawRun`) | structured card, fixed action order, focus mode | unchanged behaviour inside the Concept D shell |
| Hardware check | lists ports, no open; listen/probe with typed approval | → Instruments page with capability discovery; missing optional instruments are not errors |
| Session results (long page) | section index | → Results with anchored sections and the observation matrix |
| Collections home / new collection / import | cards; refinement put the form in a field grid and collapsed Import | → Projects (hierarchy from B); keep the compact form and the collapsed import (gui-refinement) |
| Contributor recorder | own styling (33 hex colours) | shared tokens (backlog) |
| Live capture timeline | not started (UX handoff §9) | Live capture lanes: module log on its own clock; optional instruments on separate lanes; "not synchronised" labels |

### Replace

| Component | Replacement | Reason |
|---|---|---|
| `window.prompt()`/`confirm()` approvals | in-page dialog with identical server-verified text, per run, no prefill (BR-4 rule) | unstyled, suppressible, hides context |
| "Host runner active" style status for control | BR-3 states + `IDENT` verification | host process state is not module state |
| Alignment presentation that folds limits into `<details>` | always-visible limitation tiles (alignment page) | brief §11; failed acceptance |

## 4. `claude/gui-refinement` (`05154c5`), change by change

| Change | Decision | Note |
|---|---|---|
| Nav unified on `p51.html` and `guide.html` (Acquire, Log analysis added) | **Carry forward** (superseded by the single shell in M1; apply now if M1 is later) | pure navigation |
| Header wraps ≤1340 px | **Carry forward as behaviour**; Concept D's responsive shell replaces the rule | tested at 1280 |
| Engineering notes → `details.tech` "Technical notes" | **Carry forward, with a rule**: progressive disclosure is allowed for *explanations only*. The P51 warning "A complete capture, TX_DS, or receiver reply alone does not establish successful binding" stays visible (it does, in `.warn`) | brief §12 "do not conceal critical warnings" |
| P51 step accordion; active or paused step opens automatically (`openId` in `drawSteps`) | **Carry forward** into the Experiments queue | genuine usability gain |
| Compact collection form (`.fields`) | **Carry forward** | — |
| Collapsible collection import | **Carry forward** | not safety-relevant |
| RF control section collapsed into `<details class="rfzone">` | **Do not carry forward.** Its `#controlstop` EMERGENCY RF STOP sits inside the collapsed element. The page-level stop bar still appears while a runner is active, and the path is disabled, but the pattern violates "emergency controls never inside collapsed panels" | Concept D keeps the disabled section expanded, or moves its STOP to the top bar |
| Alignment summary tiles (`data-align-offset/drift/validity/retune/identity/conditions`), validity intervals, offset±uncertainty, drift interval, retune status, separate timelines | **Carry forward the presentation pattern only**, and make every limitation visible. The refinement moved transmission identity, alias exclusion, competing correspondences and conditions into a collapsed `<details>` | the alignment candidate **failed independent acceptance**: nothing it computes is promoted to evidence or automatic action; it moves to the optional multi-instrument area |
| `test_alignment_gui.py` updated for the tiles | **Keep with the alignment code** on its branch; not part of the core suite | follows the alignment work off the critical path |
| `p51-replay.png` modified by a test run (reverted at the time) | n/a | test side effect |

## 5. Behaviour that must survive any migration step

1. Receive-only claim is scoped ("Sessions RECEIVE-ONLY").
2. STOP is persistent and never collapsible. In Concept D it is labelled for what protocol 1 actually does.
3. Typed and checkbox approvals: exact texts, server-verified, per run, never prefilled.
4. UX-23: the superseded control button is never re-enabled by polling (`$("#control").disabled=true`).
5. Requested vs measured: transmitter graphics say "REQUESTED POSITION — not measured".
6. SIMULATED and PRACTICE banners on every simulated view.
7. Raw evidence is immutable; derived analysis is separately versioned.
8. BR-1 transmitter configuration recorded with each session; BR-3 states never inferred beyond evidence.
9. Re-arm guard, focus trap, reduced motion, stable focus, glyph + text statuses.
10. Practice makes no API requests.
