# CURRENT_HANDOFF — UI/UX session (`design/unified-protocol-lab-ux`)

Checkpoint: 2026-12-21. Owner: the UI/UX, visual design and human-factors session. This is the coordination file
for the primary Claude session (takeover branch), Codex and Grok. The primary session's own handoff is
`/CURRENT_HANDOFF.md`; this branch does not modify it.

## 1. Branch state

| | |
|---|---|
| Branch | `design/unified-protocol-lab-ux` (pushed; remote head verified equal to local after every push) |
| Base | `claude/unified-protocol-lab-takeover` @ `6b8398a` |
| Merged in | takeover `b244232` (protocol-1 convergence; two conflicts resolved, see §6), takeover `878127c` (docs only, clean) |
| Not merged | `grok/unified-gui-hopdiag-analyze` @ `6aad5f4` (another agent's branch; see §5) |
| History | normal merge commits only; no rebase, no force-push; no other branch written |
| Untouched | firmware, RF timing, hardware-control semantics, typed-approval texts, P/M/R/F confirmations, server-side refusals |

## 2. Implementation status

| Feature | Status | Files |
|---|---|---|
| UX audit (23 findings, prompt inventory, rejected approaches) | done | `docs/ux/UX_AUDIT.md` |
| Design system: tokens, light/dark, status = glyph + text, shared by all three pages | done | `hopdiag-ng/app/ux/tokens.css`, `app.css`, `docs/ux/DESIGN_SYSTEM.md` |
| Transmitter profiles: Q X7 (FrSky manuals), generic two-stick; modes 1–4; channel order kept separate | done | `ux/transmitter.js`, `docs/ux/TRANSMITTER_PROFILES.md` |
| Structured instruction schema `upl-instr/1` (engine prompts, experiment steps, P51 steps; text fallback) | done | `ux/instructions.js`, `docs/ux/OPERATOR_GUIDANCE_SPEC.md` |
| Running session: structured card, animated transmitter, fixed action order, 600 ms re-arm guard, stable keyboard focus | done | `ui.html` `runView`/`drawRun` |
| Focus mode (`F`, Esc, focus trap, 64 px targets, SIMULATED banner, honest timing) | done | `ux/guidance.js` |
| Optional audio cues + UI cue log (unsynchronised-clock note; JSON download) | done; persisting the log to the session = BR-6 | `ux/guidance.js` |
| Practice mode + component reference (no API access) | done | `/guide` → `ux/guide.html` |
| Per-Collection transmitter settings | done (browser `localStorage`; evidence persistence = BR-1) | `ui.html` collView |
| Guided experiment page: readable requested/effective, primary next action, numbered operator steps | done | `ui.html` experimentView |
| P51 page: shared design, state badges, EdgeTX settings table, stop bar if a run is active, disabled control kept disabled (UX-23) | done | `p51.html` |
| Results page section index | partial (navigation only) | `ui.html` `sectIndex` |
| Static asset routes `/ux/*.js|css` (whitelist) and `/guide` | done | `hdng_app.py` |
| Live capture timeline (§15) | **not started** | — |
| Analysis visualizations (§16) | **not started** | — |
| Error-message rewrite (§18) | **partial**: recovery card only | — |
| Contributor recorder restyle | **not started** | `recorder.html` |
| In-page approval dialog (BR-4) | **not started; needs agreement from the primary session** (see §7) | — |

## 3. Test commands (each run writes its own log in `takeover/ux-logs/`)

```
node --test hopdiag-ng/app/ux/tests/test_guidance_units.js     # 18 pass
python3 tools/ux/test_ux_workflows.py                           # 53 checks, 0 failed (headless Chromium)
python3 tools/test_gui_browser.py                               # pass
python3 hopdiag-ng/host/tests/test_app_gui.py                   # FAILURES: 0 (also 0 on base 6b8398a, separate worktree)
python3 hopdiag-ng/host/tests/test_p51_workflow.py              # pass
python3 hopdiag-ng/host/tests/test_experiment_api.py            # pass
python3 hopdiag-ng/host/tests/test_experiment_plan.py           # pass
python3 hopdiag-ng/host/tests/test_experiment_live.py           # pass
python3 tools/ux/capture_screens.py docs/ux/after               # 35 screenshots
```

The last full test run was after merging `b244232` (logs `*.after-merge.log`). `878127c` changed one docs file only,
so the suites were not rerun for it. If engine prompt wording changes, regenerate the fixture first:
`python3 hopdiag-ng/app/ux/tests/engine_prompt_fixture.py > hopdiag-ng/app/ux/tests/engine_prompts.json`.

## 4. Representative screenshots (preserved in the repo)

| Workflow | Before | After |
|---|---|---|
| Operator prompt / transmitter guidance | `docs/ux/before/00-operator-prompt.png` | `docs/ux/after/00-operator-prompt-stick.png` |
| Focus mode | — (new) | `docs/ux/after/00-focus-mode.png` |
| Practice mode + component reference | — (new) | `docs/ux/after/{light,dark}-{1366x768,1920x1080}-08-practice-and-components.png` |
| P51 page | `docs/ux/before/light-1366x768-06-p51-workflow.png` | `docs/ux/after/light-1366x768-06-p51-workflow.png` |
| Guided experiment | `docs/ux/before/*-05-guided-experiment.png` | `docs/ux/after/*-05-guided-experiment.png` |
| Full set and manifest | `docs/ux/before/` (31) | `docs/ux/after/` (35) |

See `docs/ux/VISUAL_REGRESSION_REPORT.md`.

## 5. Grok `grok/unified-gui-hopdiag-analyze` (@ `6aad5f4`, based on takeover `cd73a89`)

It adds a "Log analysis" view: `#/analyze` route, `hopdiagAnalyze()`, `/api/hopdiag-log/{compatibility,analyze}`,
`hopdiag_log_analyze.py` and tests.

* **Textual conflict, one hunk:** the `<nav>` line in `ui.html`. This branch replaced the header with `.appbar`.
  Resolution: keep this branch's header and add `<a href="#/analyze" data-nav="analyze">Log analysis</a>` after
  Collections. Also extend the nav key in `route()` from
  `h[0]==="caps"||h[0]==="hw"` to `["caps","hw","analyze"].includes(h[0])`.
  The route-dispatch line, the new function and the `hdng_app.py` routes merge cleanly (checked with `git merge-tree`).
* **No style dependency problem:** the view uses `.card .note .err .badge b-ok/b-bad`, which `app.css` restyles
  compatibly.
* **Authorization:** the view uses a typed phrase ("I authorize analysis of this capture") in an in-page input that the
  server verifies. That is already the pattern BR-4 proposes. Do not change it without the primary session's
  agreement.
* **Not yet done for it:** UX review of the analyzer output (raw `<pre>` report). Candidate for the §16 work.
* Grok's branch does not contain `b244232`. Merge order: takeover → Grok → this branch, or this branch → takeover,
  then Grok with the nav fix above.

## 6. Integration checklist for the primary session

1. `git merge origin/design/unified-protocol-lab-ux` into the takeover branch. Expected conflicts: none against
   `878127c`. If you have edited `ui.html`/`p51.html` since, the only places this branch changed are the header,
   the home banner, `runView`/`drawRun`, collView (transmitter card), experimentView (simulator panel,
   buttons, step card) and `p51.html` (header, step cards, controlPoll, stop bar).
2. Keep `hopdiag-ng/app/ux/` (7 files plus `tests/`) and the two routes in `hdng_app.py`.
3. **UX-23:** keep `$("#control").disabled=true` in `p51.html` `controlPoll()`. Your `b244232` re-enables the
   "(unavailable)" button on load. The server still refuses it.
4. Run §3. `test_app_gui.py` asserts "RECEIVE-ONLY" in the header. The badge now reads "Sessions RECEIVE-ONLY".
5. Rebuild the review package and rerun `tools/test_extracted_gui_package.py`. This was **not** done on this
   branch (BR-7). `build_gui_review.py` copies `app/` recursively, so `app/ux/` should be included.
6. Decide BR-1 (persist transmitter configuration with the evidence) and BR-3 (firmware-confirmed control state). See
   `docs/ux/UX_BACKEND_REQUIREMENTS.md` (BR-1 to BR-7).
7. If engine prompt wording changes: regenerate `engine_prompts.json` (§3).

## 7. Authorization rule for future UI work

An in-page approval dialog may only change **how** the existing requirement is presented. It must:
* send exactly the same `confirm` text and confirmations, verified by the same server code;
* not prefill, auto-complete or accept a near match;
* keep per-run approval (no "remember");
* not be merged before the primary session agrees.

## 8. Known defects and limitations

| ID | Defect / gap | Severity |
|---|---|---|
| D-1 | Transmitter configuration is per-browser (`localStorage`), so it is not part of the exported evidence (BR-1). | medium |
| D-2 | Trim press count and some phase semantics are parsed from engine wording. The fixture test detects drift, but structure would be safer (BR-2). | low |
| D-3 | The "Activity log" `<details>` in the running session closes on every 900 ms redraw (pre-existing; not fixed). | low |
| D-4 | Q X7 button, trim and power placement is schematic, as labelled. Switch-pair inner/outer order is unverified. | low |
| D-5 | P51 control status reports the host process only; no firmware-confirmed state is shown (BR-3). | medium |
| D-6 | Results page remains very long; only a section index was added. | low |
| D-7 | No Windows, high-DPI or hardware run. Headless Chromium on Linux only. Audio was tested only as "requested" log entries, not by ear. | medium |
| D-8 | Review package not rebuilt with `app/ux/` (BR-7). | medium |
| D-9 | `prompt()`-based typed approvals remain on `/p51` and the hardware check (UX-07/18; BR-4, needs agreement). | low |
| D-10 | Contributor recorder, capabilities and hardware-check pages are only re-skinned (shared CSS), not redesigned. | low |

## 9. Safest next checkpoint to resume

**Live capture timeline on the session results page, read-only.** It is the safest because it:
* only reads data the API already returns (`operator` log, `progress`, `captures` index in
  `collections/<id>/sessions/<sid>`). No backend or schema change is needed;
* does not touch authorization, the running-session flow or the P51 page;
* has one honesty constraint to test: lanes from different clocks (host wall time and module ticks) are drawn as
  separate lanes and labelled "not synchronised". Operator prompts are placed on the host-clock lane only.

Suggested steps:
1. Add `timeline(v)` in `ui.html` `sessionView`, rendering SVG lanes: operator prompts, captures (by phase) and
   interruptions/errors from `progress`.
2. Add a test in `tools/ux/test_ux_workflows.py` that runs a simulated session, asserts the timeline renders with
   the "not synchronised" label, and checks that SIMULATED captures are labelled.
3. Screenshot it, commit and push.

After that: §18 error messages (frontend text only); then §16 analysis visuals (existing metrics only, with sample
sizes); then the contributor recorder restyle; then BR-4, only after agreement.
