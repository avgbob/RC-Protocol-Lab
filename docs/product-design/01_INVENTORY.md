# Phase 1: application inventory (current state)

**Base audited.** `claude/unified-protocol-lab-takeover` @ `fca1a7d` (latest integrated takeover), unmodified. This branch (`design/protocol-lab-product-modernization`) changes no production file.

**Method.**
- `hdng_app.py` was launched against an empty Collections root and driven in headless Chrome by `tools/ux/capture_screens.py`, plus two extra captures (Acquire, Log analysis, phone and tablet).
- Captures at 1366×768 and 1920×1080, light and dark.
- Source read alongside: `ui.html`, `p51.html`, `ux/guide.html`, `recorder.html`, `ux/*.js/css`, `hdng_app.py`, `hosted/*`.
- No serial port opened.

**Screenshots.** `inventory/screenshots/` (53 images, quantised PNG, `manifest.json`).

**Builds on.** The earlier UX pass: `docs/ux/UX_AUDIT.md` (UX-01…UX-23) and `docs/ux/DESIGN_SYSTEM.md`. Findings that pass fixed are not repeated; this inventory adds what a product-level redesign needs.

## 1. Surfaces, routes and where functionality lives

| # | Surface | Route / file | Function | Primary user | Screenshot |
|---|---|---|---|---|---|
| S1 | Collections home | `ui.html#/` `home()` | list, create and import investigations; first-run "Try it with a simulated transmitter" | all | `*-01-home`, `00-first-run-empty` |
| S2 | Collection | `#/c/<id>` `collView()` | setup (controls), transmitter guidance (profile, stick mode, module label), sessions table, dump import, new-session wizard, guided experiment links, contributor checklist, rename/verify/export/archive | researcher, contributor | `*-02-collection` |
| S3 | New session wizard | inline in S2 | source (simulation / IRX4 / MPM-v2 / corpus), receive-only checklist | all | `00-new-session-wizard*` |
| S4 | Running session | `#/run` `runView()`/`drawRun()` | operator prompts, transmitter graphic, Done/Skip/Pause/Stop action bar, focus mode, audio cues, terminal | operator | `00-running-session`, `00-operator-prompt*`, `00-focus-mode` |
| S5 | Session results | `#/c/<id>/s/<sid>` `sessionView()` | findings (MEASURED/DERIVED/INFERRED/UNRESOLVED), hypotheses, next captures, annotations, compare, reanalyse, export; about 6,700 px long | researcher | `*-07-session-results`, `00-session-finished` |
| S6 | Capabilities | `#/caps` | instrument capability matrix with evidence levels (datasheet/source/simulated/hardware) | all | `*-03-capabilities` |
| S7 | Hardware check | `#/hw` `hwView()` | list ports/USB IDs/drivers (no open); optional listen/probe with typed approval | operator | `*-04-hardware-check` |
| S8 | Guided experiment | `#/experiment/<id>` `experimentView()` | P51 A1→control transition plan table; live guided capture (1–2 receivers, typed approval); simulated protocol-1 control experiment with P/M/R/F confirmations and emergency stop; alignment panel | researcher | `*-05-guided-experiment` |
| S9 | Acquire | `#/acquire` `acquireView()` | read-only acquisition: simulated fixture, file replay, Web Serial (read-only); SHA-256; authorize analysis | hosted and local | `*-09-acquire` |
| S10 | Log analysis | `#/analyze` `hopdiagAnalyze()` | compatibility table of HOPDIAG builds; submit a log to the pinned analyzer with an authorization sentence | researcher | `*-10-log-analysis` |
| S11 | P51 R2 workflow | `/p51` (`p51.html`) | D1–D4/A0 step plan with EdgeTX settings, read-only USB recording, disabled computer-control A0 section with RF stop bar, fixture replay, session analysis/event timeline | P51 researcher | `*-06-p51-workflow` |
| S12 | Practice | `/guide` (`ux/guide.html`) | practise operator prompts; component reference | learner | `*-08-practice-and-components` |
| S13 | Contributor recorder | `recorder.html` (only with `--contributor`) | contributor capture flow; own styling (33 hex colours, no tokens) | contributor | not captured (separate process) |
| S14 | Report | `/report` | printable report | researcher | n/a |
| S15 | Hosted sign-in | `ui.html` with `HOSTED=1`, `AUTH=local` | local accounts, CSRF; same pages | hosted users | via `test_hosted_browser` |
| S16 | Agent/MCP tool server | `hosted` `/api/agent/*`, `/api/mcp` | deterministic tools for external AI; consent sentence; forbidden set (`open_serial`, `rf_start`, `transmit`…) | AI clients | no UI |

**API surface (local `hdng_app.py`).** `/api/…`: collections, sessions, captures, setup, transmitter, readiness, annotations, compare, reanalyse, followup, export, archive, rename, verify, import-dump, contrib/contribution, experiments/live, p51 workflow/record/control/control-simulator, listen/probe, hopdiag-log/analyze; static `/ux/`, `/guide`, `/p51`, `/report`.

## 2. Components (as implemented)

| Component | Where | Notes |
|---|---|---|
| App bar `.appbar` | ui, p51, guide | three variants (different brand text, badges and nav sets); recorder has none |
| Status `.st-*` (glyph + text) | tokens.css | ok/warn/bad/info/idle/sim/rf/rec. Coexists with legacy `.badge b-*` (22 uses) and `.lab MEASURED…` |
| Buttons: primary, `.sec`, `.dang`, `.btn-stop`, `.btn-bench`, `.ev` | app.css | `.ev` chips and `.dang` overlap semantically |
| Card, grid, row, toolbar, kv | app.css | cards are the only container; everything is a card |
| Notes `.banner` `.note` `.warn` `.err` | app.css | 4 callout styles; long engineering prose inside |
| Tables (23 in ui.html) | everywhere | no sorting, filtering or sticky headers; long tables in S5 |
| Action bar, stop bar, focus mode, transmitter SVG, action card, practice banner | ux/*.js | strongest part of the current UI (UX pass) |
| Dialog (1) and `window.prompt()` ×6 / `confirm()` ×7 / `alert()` ×2 | ui, p51, recorder | typed approvals still use native prompts in places (UX-07/18 open) |
| Section index `.sectidx` | S5 | the only in-page navigation |
| Disclosure `<details>` (12 in ui) | technical details | used inconsistently (raw JSON vs content) |

## 3. Duplicated components and inconsistent interaction patterns

- **Three app bars.** `ui.html` (7 nav items + two scope badges + version), `p51.html` (5 items, "RF control disabled" badge), `guide.html` (5 items, PRACTICE badge). Acquire and Log analysis are unreachable from P51 and Practice.
- **Two status systems.** `.st` with glyph + text, and legacy `.badge` (with glyphs only for ok/bad/warn; `b-off` has none). Plus evidence labels `.lab`, a third.
- **Approvals: four patterns.**
  - typed sentence in an `<input>` (S8, S9, S10);
  - typed sentence in `window.prompt()` (S11 recording and control, S7 listen/probe);
  - checkbox sets (P/M/R/F in S8; propellers in S8 live);
  - `confirm()` for destructive collection actions.
- **Run controls: three places.** The running session (S4), the guided experiment (S8) and the P51 workflow (S11) each have their own Start/Stop/Pause vocabulary. Examples: "Finish capture" vs "Stop and keep results" vs "Stop recording" vs "Stop session and receiver".
- **Capture import: three entry points.** Dump import in S2, fixture replay in S11, acquisition in S9. Each has different provenance wording.
- **Experiment plans: two shapes.** The S8 table and the S11 step cards describe the same P51 research programme.
- **Evidence labels.** Findings use MEASURED/DERIVED/INFERRED/UNRESOLVED; capabilities use datasheet/source/simulated/hardware; alignment uses valid/conditional/…; firmware uses CANDIDATE/HW-UNVALIDATED. These are four vocabularies with no shared visual grammar.

## 4. Missing or weak states

| State | Where missing |
|---|---|
| Loading | Every route renders nothing until `api()` resolves; no skeletons. Long operations (reanalyse, export, import) show text only, or nothing |
| Error | Global "The application is not answering" replaces the page; per-section errors are prepended to `main` and scroll away |
| Disconnected | Live capture shows `Connected: no` as text; there is no persistent instrument-connection indicator in the chrome |
| Disabled | Disabled buttons rarely say why (exceptions: the superseded A0 button, which states "unavailable"); P51 step actions without a collection say only "Create a Collection" |
| Empty | Good on S1 first run (UX-15 fixed S2 setup); missing for sessions-with-no-captures in S5, compare with one session, analysis with no findings |
| Partial/degraded evidence | Capture integrity (e.g. A048 `usbdrop_bytes=1170`, degraded) appears only inside JSON details |
| Phone (<600 px) | Navigation is unreachable: nav scrolls off the app bar, with no menu (`light-phone-01-home`) |

## 5. Typography, spacing, colour, iconography, accessibility

- **Type.** One family (Segoe UI/system-ui); a 15 px base and scale exist in tokens. But ui.html has 25 inline `style=` attributes and ad-hoc sizes (1.05, 1.02, .78 rem); recorder.html has 12 ad-hoc sizes and 33 hex colours outside the tokens. Headings are mostly h3 inside cards; page titles are h2 at 1.15 rem, barely heavier than body.
- **Spacing.** One card padding everywhere. Dense data (tables) and prose share the same rhythm, so tables feel loose and prose feels cramped.
- **Colour.** The semantic tokens are good (ok/warn/bad/info/sim/rf). Accent blue is also used for links, primary buttons, active nav and operator-prompt borders, so emphasis is not specific.
- **Iconography.** Only status glyphs (✔▲✖●○◇⚡⏺) and the transmitter SVG. No icons for object types (capture, device, firmware, experiment, finding), so lists rely on text alone.
- **Accessibility.**
  - Good: skip link, focus ring, glyph + text status, dialog focus trap, reduced motion.
  - Gaps:
    - `prompt()` approvals are not styleable or announceable;
    - tables lack captions and scope in several places;
    - 26 `aria-` and 19 `role=` uses in a 654-line app;
    - no landmark for secondary navigation;
    - colour-only differences remain for `b-off`;
    - long pages without a heading hierarchy (S5) are hard to navigate by screen reader.

## 6. Information architecture and discoverability

- **No overview.** Users land in a Collections list; there is no lab-level view of instruments, firmware, open questions or recent activity.
- **Collections mix two concepts.** A Collection is both a project (the investigation) and an evidence container. There is no notion of equipment beyond the transmitter guidance form inside S2, and no firmware library at all.
- **The P51 programme is split** across S8 (guided experiment), S11 (P51 workflow) and S5 (results). A researcher has to know the three URLs.
- **Hidden capabilities:**
  - `/report` (no link in nav);
  - the contributor recorder (`--contributor` flag only);
  - Compare and Reanalyse (inside S5 only);
  - session annotations;
  - the Capabilities matrix (linked, but not referenced from where it matters, e.g. the wizard);
  - the hosted agent/MCP tools (no UI);
  - alignment evidence (inside completed-run details only);
  - the component reference (bottom of Practice).
- **Workspace modes are implicit.** Learner material (Practice, operator guidance) and researcher material (hypotheses, evidence labels) are interleaved in the same pages.

## 7. Safety and evidence controls that must be preserved (non-negotiable inputs to every concept)

| Control | Where | Rule for the redesign |
|---|---|---|
| Scoped receive-only claim | app bar `Sessions RECEIVE-ONLY`; S1 banner | always visible in chrome; scoped to what it covers (UX-01) |
| RF-capable zones | `.rfzone`, `.st-rf`, S11 control section | distinct, never styled as ordinary; disabled state stated |
| Emergency STOP | persistent stop bar (S11), `.btn-stop`, simulator emergency stop (S8), session Stop (S4) | always visible while anything runs; fixed position; destructive style; never behind a menu or collapsed panel |
| Typed authorization sentences | S8 live and simulated, S9, S10, S11, S7 | exact wording preserved; redesign moves them into styled in-page dialogs (no `prompt()`), never weakens them |
| Physical prerequisites P/M/R/F, propellers removed | S8 | explicit checkboxes before ARM; never pre-checked |
| Superseded path stays disabled | S11 `#control` (UX-23) | the redesign must not re-enable it by polling or styling |
| Simulated/practice labelling | purple `.st-sim`, hatched banner | every simulated datum labelled; prototypes use the same rule |
| Requested vs measured | transmitter graphic captions | never imply a movement was detected |
| Evidence integrity | SHA-256 on every capture; "never changed afterwards"; export checksum verification; import never overwrites | hashes visible at provenance level; raw data always reachable |
| Evidence levels | MEASURED/DERIVED/INFERRED/UNRESOLVED; capability evidence levels; alignment statuses | unified grammar, but no level merged into another |
| Agent boundary | hosted tools: consent sentence, forbidden set, no model calls | an AI panel may only invoke the existing deterministic tools; never serial, firmware or RF |
| Deployment modes | standalone offline (`hdng_app.py`), self-hosted (`hosted/`), optional cloud-assisted | no build step, no framework, no external fonts or CDNs in the product |
