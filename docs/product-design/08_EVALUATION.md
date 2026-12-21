# 08 · Evaluation, recommendation, migration plan and backlog

## 1. Method and evidence

The comparison uses the current app at `fca1a7d` (inventory screenshots, 53 images) against the three prototype concepts (105 images). Measured inputs:

| Measure | Current app | A Bench | B Drafting | C Console | Source |
|---|---|---|---|---|---|
| Base font | 15 px | 13 px | 13.5 px | 14 px | `evaluation/density_probe.json` |
| Median table row | 76 px (capabilities table, wrapping cells; different content) | 26 px | 29 px | 34 px | same |
| Chrome height above content | 48 px | 44 px | 74 px | 46 px | same |
| Top-level destinations in chrome | 7 (+3 more on separate pages) | 12 | 12 | 12 | same; inventory §1 |
| Phone navigation reachable | **no** | yes | yes | yes | inventory §4; `*-phone-*.png` |
| WCAG AA token pairs | tokens largely AA (not re-measured here) | all pass | all pass | all pass | `evaluation/contrast.json` |
| Unnamed controls (8 pages) | not measured | 0 | 0 | 0 | `evaluation/a11y_probe.json` |
| Approval patterns | 4 (incl. `prompt()` ×6) | 1 dialog | 1 dialog | 1 dialog | inventory §3 |
| STOP locations | 4 different controls | 1, always in top bar | 1 | 1 | inventory §7 |
| Tabs to reach STOP when running | n/a (varies by page) | 12 | 12 | 12 | a11y probe |

Limits:
- The prototype holds representative data, not full production content.
- Row heights are indicative because the content differs.
- No usability study with real users has been run. The scores below are an expert review against these measurements, not user-tested results.

## 2. Scores (1 = poor, 5 = strong)

| Criterion | Current | A Bench | B Drafting | C Console | Why |
|---|---|---|---|---|---|
| Information density | 2 | **5** | 4 | 3 | A fits about 2.9× more table rows than the current app; C trades density for reading comfort |
| Discoverability | 2 | 3 | 4 | **5** | Current hides /report, compare, MCP, recorder. A's icon rail needs hover. B's tree shows objects. C labels everything, shows shortcuts and has a palette |
| Accessibility | 3 | 4 | 3 | **4** | All three pass contrast and keyboard probes. B's uppercase headings and grid background reduce readability. A's dark-first default is harder in bright labs |
| Consistency | 2 | 4 | 4 | 4 | One shell, one STOP, one dialog, one evidence grammar in every concept |
| Professional appearance | 3 | **5** | 4 | 4 | A reads as instrumentation. B as CAD. C as a modern engineering tool. None uses gradients or decorative cards |
| Usability (task flow) | 2 | 4 | 3 | **4** | B's two side panels crowd the view under 1300 px. A and C keep the view wide |
| Safety visibility | 4 | **5** | 4 | 4 | All keep STOP, the scoped claim and RF zones. A's inspector additionally shows RF-capable devices on the bench at all times |
| Researcher suitability | 3 | 4 | **5** | 4 | B's browser tree and properties suit tracing objects. A and C reach the same through the trace and palette |
| Learner suitability | 3 | 2 | 2 | **5** | C's labels, sentence case and Learn callouts read best. A's icons and dark density intimidate |
| **Total (/45)** | 24 | 36 | 33 | **37** | |

## 3. Recommended direction: C "Console" as the base, with A's bench inspector

- **Base: Concept C.** Labelled grouped navigation, command palette, `g`+key shortcuts, sentence-case type, 14 px base and teal accent. It scores best for discoverability and learners, and close to the best everywhere else.
- **Add A's bench inspector** as a right-hand panel, shown by default in the Workbench and Research presets and collapsible in Learn. It holds run state, instruments, RF-capable devices on the bench and the clock-domain note. This recovers A's best safety and state visibility.
- **Add a "compact" density** (A's `--cell` and `--fs`) as a user setting for Research, so dense analysis is one switch away.
- **Dark by default, light by user choice** (owner decision, 2026-12-21). The dark theme comes from the C tokens, and A's dark live-capture lanes can be adopted for the capture view. The switch is in the top bar, `Shift+T` and Settings, and it persists per user. Because A's "dark-first is harder in bright labs" weakness is covered by the switch, A's 1-point accessibility deduction no longer separates it from C.
- **From B, adopt only the project browser tree** as an optional panel on project pages. Leave out the grid background and uppercase headings.

Before production work starts, this direction should be confirmed at the review gate (see `REVIEW_GATE.md`), ideally after a short hallway test with one learner and one researcher.

## 4. Migration plan (no framework, no build, incremental)

Each step is a separate branch and review. Every step keeps the existing suites green:
- `test_app_gui`;
- `ux_workflows` (53);
- `gui_browser`;
- hosted browser;
- log browser;
- alignment GUI.

Every step also keeps offline, self-hosted and cloud-assisted deployment working.

| Step | Scope | Safety-relevant? | Acceptance |
|---|---|---|---|
| M0 | Token swap: add C (and A-compact) token sets to `ux/tokens.css`; map existing `.badge` to `.st`; no layout change | no | screenshot diff reviewed; contrast script on production tokens |
| M1 | **Unified shell**: one header across `ui.html`, `p51.html` and `guide.html`; persistent STOP in the header wired to the *existing* stop handlers; phone tab bar | **yes**: STOP wiring | independent review; existing stop tests plus new "STOP visible on every route while running" test |
| M2 | **Typed-authorization dialog** replaces `window.prompt()` ×6 and in-page inputs, with **identical sentences** | **yes** | independent review; test that every sentence string is unchanged; Escape never authorizes |
| M3 | IA: Overview landing; old hash routes redirect (`#/c/<id>` → project); Collection presented as Project + evidence without changing the on-disk format | no (read paths only) | route-compat tests; collections created by old builds open unchanged |
| M4 | Inventory and Firmware library as new local JSON stores; import never overwrites; provenance per field | no | schema tests; import diff test |
| M5 | Evidence board and provenance trace over existing finding/capture data; finding states added as a separate field (levels untouched) | no | trace links resolve to existing files and hashes |
| M6 | Presets (CSS-only visibility) | no | test that safety chrome is identical in all presets |
| M7 | Assistant UI over the existing hosted MCP tools; forbidden set and consent sentence unchanged | **yes**: boundary | independent review; test that forbidden tools are not callable from the UI |

Not touched at any step: firmware, RF behaviour, serial contracts, experiment engines, safety logic, alignment engine.

## 5. Prioritized backlog

| ID | Pri | Item | Step |
|---|---|---|---|
| PD-01 | P0 | Persistent STOP in a single shared header on all pages, wired to existing handlers | M1 |
| PD-02 | P0 | Phone navigation (bottom tab bar); fixes unreachable nav | M1 |
| PD-03 | P0 | Replace `window.prompt()`/`confirm()` approvals with the typed dialog, sentences unchanged | M2 |
| PD-04 | P0 | Add STOP to the skip-link menu, and review a global stop shortcut with the safety owner (12 tabs today, after the skip link and theme switch) | M1 |
| PD-05 | P1 | Lab Overview landing page with Needs attention and Safety posture | M3 |
| PD-06 | P1 | Capture integrity status shown everywhere the capture appears (e.g. A048 degraded) | M3 |
| PD-07 | P1 | Unified evidence grammar (`.st`, `.fs`, `.pv`, level text) | M0/M5 |
| PD-08 | P1 | Pane-level loading, error, empty, disconnected and disabled-why states | M0–M3 |
| PD-09 | P1 | Hardware inventory with per-unit IDs and per-field provenance | M4 |
| PD-10 | P1 | Firmware library by hash with review status; never offers flashing | M4 |
| PD-11 | P2 | Project dashboard (question, findings, questions, equipment, captures, next step) | M3/M5 |
| PD-12 | P2 | Provenance trace from finding to raw file and hash | M5 |
| PD-13 | P2 | Command palette and `g`+key shortcuts | M3 |
| PD-14 | P2 | Learn / Workbench / Research presets | M6 |
| PD-15 | P2 | Split the 6,700 px session results page into anchored sections | M5 |
| PD-16 | P2 | Export → Report; Compare as an action; reveal hidden features (inventory §6) | M3 |
| PD-17 | P3 | Contributor recorder onto shared tokens (remove 33 hex colours) | M0 |
| PD-18 | P3 | Assistant UI over existing deterministic tools | M7 |
| PD-19 | P3 | Inventory relationship map from connections and captures | M4 |
| PD-20 | P3 | Optional project browser tree (from B) | M5 |
| PD-21 | P3 | Compact density setting | M0 |
| PD-22 | P0 | Dark default with a persistent per-user light/dark switch (top bar, `Shift+T`, Settings) | M0 |

## 6. Open questions for the review gate

1. Is C + A-inspector the chosen direction, or should A (densest, most "instrument") lead?
2. Should a global STOP keyboard shortcut exist, and if so, which key? This is a safety-owner decision.
3. Should the Collection on-disk format stay as-is with a presentation layer (proposed), or should projects get their own store?
4. Inventory photos: kept local only (proposed), or also synced in self-hosted mode?
