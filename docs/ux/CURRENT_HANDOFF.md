# CURRENT_HANDOFF — UI/UX session (`design/unified-protocol-lab-ux`)

Owner: the UI/UX, visual design and human-factors session. This file is for coordination with the primary Claude
session (takeover branch) and the Codex sessions. The primary session's own handoff is `/CURRENT_HANDOFF.md`, which
this branch does not modify.

## Branch state

* Branch `design/unified-protocol-lab-ux` was created from `claude/unified-protocol-lab-takeover` @ `6b8398a`. It has
  since merged takeover `b244232` (a normal merge commit, no rebase, no force-push).
* It never writes to `main`, the takeover branch, Codex branches or other agents' branches.
* Firmware, RF timing, hardware-control semantics and authorization checks are unchanged. The typed-approval texts,
  the P/M/R/F confirmations and the server-side refusals are untouched.

## What is done

| Area | Where |
|---|---|
| UX audit: 23 prioritized findings, prompt inventory, rejected approaches | `docs/ux/UX_AUDIT.md`, `docs/ux/before/` |
| Design system: tokens, light/dark, status with glyph + text, shared chrome for all three pages | `hopdiag-ng/app/ux/tokens.css`, `app.css`, `docs/ux/DESIGN_SYSTEM.md` |
| Transmitter profiles: Q X7 (from FrSky manuals), generic two-stick; stick modes 1–4; channel order kept separate | `ux/transmitter.js`, `docs/ux/TRANSMITTER_PROFILES.md` |
| Structured instructions `upl-instr/1` from engine prompts, experiment definitions and P51 steps | `ux/instructions.js`, `docs/ux/OPERATOR_GUIDANCE_SPEC.md` |
| Running session: structured card + animated transmitter, focus mode (`F`), fixed action order, 600 ms re-arm guard, stable keyboard focus | `ui.html` (runView/drawRun) |
| Optional audio cues (off by default), UI cue log with explicit clock note | `ux/guidance.js` |
| Practice mode and component reference, no API access | `/guide` → `ux/guide.html` |
| P51 page: shared design, state badges, EdgeTX settings table, persistent stop bar if a control run is ever active | `p51.html` |
| Server: static `/ux/<name>.(js\|css)` (filename whitelist) and `/guide`. No API change. | `hdng_app.py` |

## Tests (logs in `takeover/ux-logs/`, one file per run)

| Suite | Result |
|---|---|
| `node --test hopdiag-ng/app/ux/tests/test_guidance_units.js` | 18 pass (Mode 1–4 mapping; the drawn direction equals the engine's own wording for every generated stick prompt; fixture freshness against `engine.py`; fallbacks; Q X7 switch list) |
| `python3 tools/ux/test_ux_workflows.py` | 53 checks pass (practice makes zero API requests; stick modes in the UI; unknown-mode refusal; reduced motion; keyboard/Esc/focus return; a live simulated session answered and stopped from focus mode with captures kept; cue log; P51; three resolutions) |
| `tools/test_gui_browser.py` | pass (after merge) |
| `hopdiag-ng/host/tests/test_app_gui.py` | `FAILURES: 0` on this branch, and on base `6b8398a` in a separate worktree (`test_app_gui.BASE-6b8398a.log`) |
| `test_p51_workflow.py`, `test_experiment_api.py`, `test_experiment_plan.py`, `test_experiment_live.py` | pass |

## For the primary session (please read)

1. **UX-23 (your `b244232`):** `p51.html` `controlPoll()` sets `$("#control").disabled = s.running`, which re-enables
   the "(unavailable)" A0 button after page load. The server still refuses it, so there is no RF risk. This branch sets
   it to `true`; please carry that over when you merge, or tell me if you intend otherwise.
2. **Merge expectations:** `ui.html` and `p51.html` now load `/ux/tokens.css`, `/ux/app.css` and three scripts. Their
   inline `<style>` blocks are gone. `tools/build_gui_review.py` copies `app/` recursively, so the package includes
   `app/ux/`, but the package test has not been re-run on this branch (BR-7).
3. **Interface requests:** BR-1 to BR-7 in `docs/ux/UX_BACKEND_REQUIREMENTS.md`. The most important are BR-1 (persist
   the transmitter configuration with the evidence) and BR-3 (firmware-confirmed control state).
4. **If you change engine prompt wording**, run
   `python3 hopdiag-ng/app/ux/tests/engine_prompt_fixture.py > hopdiag-ng/app/ux/tests/engine_prompts.json` and the
   unit test. A wording change that alters a direction will fail the test, which is intended.

## Remaining work (UI/UX)

* BR-4: in-page typed-approval dialog, which needs coordination.
* Live capture timeline overlay (operator instructions, capture interruptions) on the results page (§15). Planned
  data: operator.jsonl + progress + capture index. The timeline must not imply cross-clock synchronisation.
* Analysis visualizations (§16), using only existing metrics, with sample sizes and SIMULATED/OBSERVED labels.
* Hardware check and capabilities pages: error-message rewrite (§18, what happened / known / unknown / next).
* Contributor recorder (`recorder.html`): adopt tokens, which is a separate acceptance bar.
* Windows/high-DPI check on real hardware; demonstration recording of focus mode.

## Dependencies and limits

* No hardware or Windows run in this workspace. Headless Chromium on Linux only.
* Transmitter configuration lives in browser `localStorage` until BR-1.
* Practice timing (3 s / 2 s / 3 s) is the assignment's illustrative example, labelled as such everywhere.
