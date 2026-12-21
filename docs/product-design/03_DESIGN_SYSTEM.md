# 03 · Design system (shared by all concepts)

The system has two layers:
- **Shell and components** (`prototype/core.css`): concept-agnostic and driven only by CSS variables.
- **Concept token sets** (`prototype/concepts.css`): one block per concept × theme.

Adopting a concept means copying one token block into `ux/tokens.css`. No framework and no build step are needed, and no fonts or CDNs are fetched. This keeps the standalone-offline, self-hosted and cloud-assisted deployments identical.

## 1. Tokens

| Group | Tokens | Notes |
|---|---|---|
| Type | `--font` (system UI stack), `--mono` (Cascadia/SF Mono/Consolas/Liberation), `--fs`, `--fs-xs`, `--fs-sm`, `--fs-h1`, `--fs-label`, `--label-case`, `--label-ls`, `--h-weight`, `--h-case` | No web fonts (offline). Numbers always `font-variant-numeric: tabular-nums` |
| Surface | `--bg`, `--panel`, `--panel-2`, `--chrome`, `--field`, `--hover`, `--sel`, `--line`, `--line-2` | Two line weights only |
| Ink | `--ink`, `--ink-2` (secondary), `--ink-3` (tertiary, ≥3:1), `--chrome-ink`, `--chrome-ink-2` | |
| Interaction | `--accent`, `--accent-ink`, `--focus` | Accent is for *selection and primary action only*, not links, status or prompts (fixes inventory §5 "emphasis is not specific") |
| Semantic | `--ok`, `--warn`, `--bad`, `--info` each with `-bg` | Used only through `.st`, `.fs`, `.pv`, `.callout` |
| Safety | `--stop`, `--rf`/`--rf-bg`, `--sim`/`--sim-bg` | Same meaning in every concept; never reused for decoration |
| Layout | `--rail-w`, `--tree-w`, `--insp-w`, `--top-h`, `--sub-h`, `--status-h`, `--gap`, `--page-pad`, `--pane-pad`, `--cell` | Density is set by `--cell` and `--fs` |
| Shape | `--r`, `--r-pane`, `--r-pill`, `--r-mark` | A 3 · B 0 · C 6/8 |

**Contrast.** Every concept and theme pair is measured by `prototype/contrast.py` (results in `evaluation/contrast.json`). All pairs meet WCAG AA:
- text 4.5:1;
- tertiary text, accent on panel, STOP outline and focus ring 3:1;
- white on STOP 4.5:1.

Eight pairs failed on the first run and were corrected (A-light accent/focus/ok/rf, B-light ok/rf, B-dark stop, C-light ok).

## 2. Spacing and density

- **One 4 px grid.** Panes use `--pane-pad`; table cells use `--cell`. Prose and tables no longer share one rhythm, which fixes the current issue that tables feel loose and prose feels cramped.
- **Density presets come from the concept:**
  - A uses a 4×8 px cell, about 26 px rows;
  - B uses 5×8, about 29 px;
  - C uses 7×10, about 34 px.
- The current app's capabilities table measures about 76 px median rows at 15 px base (`evaluation/density_probe.json`). The content differs, so this is indicative, not a like-for-like comparison.
- A future user density setting would only override `--cell` and `--fs`.

## 3. Colour semantics: one grammar for four vocabularies

The current app has four unrelated evidence vocabularies (inventory §3). The design keeps every level distinct but gives them **one visual grammar**:

| Component | Answers | Values | Visual |
|---|---|---|---|
| `.st` status | What state is this thing in? | ok · warn · bad · info · off · sim · rf | glyph + text, bordered pill |
| `.fs` finding state | How far is this conclusion established? | CONFIRMED · CONDITIONAL · REFUTED · UNVERIFIED | mono caps chip; REFUTED struck through but kept visible |
| level (mono text) | How was it obtained? | MEASURED · DERIVED · INFERRED · UNRESOLVED (existing) | plain mono text beside the finding; never coloured |
| `.pv` provenance | Who or what says this datum is true? | VERIFIED (repository/capture file) · OPERATOR (typed by a person) · INFERRED (analysis) · SIMULATED | small mono tag with a dashed border for SIMULATED |

Alignment statuses (valid / conditional / invalid / unknown) and firmware review statuses (bench / candidate / blocked / rejected / untested) are rendered with `.st`, keeping their own words. No level is merged into another.

## 4. Iconography

A single inline SVG sprite (`index.html`), 1.5 px stroke, 24 px grid, `currentColor`. It has no icon font and makes no network requests.
- **Navigation:** overview, project, inventory, workbench, capture, experiment, analysis, protocol, firmware, evidence, assistant, settings, search, more.
- **Object kinds:** aircraft, transmitter, rf-module, instrument, accessory. These are new; the current app has no object icons (inventory §5).
- **Actions:** stop, rec.
- Status glyphs stay as text characters (✔ ▲ ✖ ● ○ ◇ ⚡) so they read in plain-text exports and screen readers.

## 5. Components

| Component | Class | Replaces / unifies |
|---|---|---|
| App shell (top, sub, rail, tree, view, inspector, status, tab bar) | `.shell` grid areas | 3 different app bars in ui.html, p51.html, guide.html |
| STOP | `.stopbtn` | `.btn-stop`, S11 stop bar, S8 emergency stop, S4 Stop. **One control, always in the top bar.** |
| Typed authorization dialog | `<dialog>` + `.typed` | `window.prompt()` ×6 and the in-page inputs. Exact sentence shown and required; Escape cancels; never pre-filled |
| Status, finding state, provenance | `.st`, `.fs`, `.pv` | `.st`, `.badge`, `.lab` |
| Callouts | `.callout.sim`, `.callout.rf`, `.callout.learn` | hatched banners, `.rfzone` notes, operator guidance |
| Stat tile | `.stat-tile` | (new) numbers only, no icons or sparklines |
| Data table | `table.t` | sticky header, tabular numbers, row → detail via `data-go` |
| Key/value | `.kv` | device specs, capture summary |
| List | `.list .it` | project, capture and finding lists |
| Device card | `.dcard` + `.illus` | (new) grid view; illustration clearly labelled "no photo on file" |
| Capture lanes | `.traces .lane` | live view; unmonitored channels say "absence here is not evidence" |
| Stepper | `.steps` | the S8 table and the S11 step cards (two experiment shapes) |
| Provenance chain | `.chain` | (new) finding → derivation → capture → raw file and hash |
| Relationship map | `.rel` (SVG) | (new) inventory relationships |
| Command palette | `.palette` | (new) |
| Segmented control | `.seg` | view switches (list/grid/relationships) |
| Chat | `.chat .msg` | (new) assistant, with each tool call shown above its answer |

Missing states the system defines for production (inventory §4):
- **Loading:** pane-level skeleton rows; the header and chrome never blank.
- **Error:** in-pane `.callout` with retry, never replacing the whole page.
- **Disconnected:** instrument `.st off` in the status bar and inspector.
- **Disabled:** a button with `aria-describedby` reason text that is always rendered.
- **Empty:** sentence plus one primary action.
- **Degraded evidence:** `.st warn` beside the capture everywhere it appears (shown for A048 in the prototype).

## 6. Responsive layouts

| Width | Layout |
|---|---|
| ≥1181 px | Full shell for the concept (rail/tree/inspector as defined) |
| 761–1180 px (tablet) | Tree and inspector hidden; A keeps its icon rail; B keeps workspace tabs (scrolling); C collapses the sidebar to icons |
| ≤760 px (phone) | Single column; bottom tab bar (Overview, Projects, Capture, Inventory, More); **top bar keeps run state and STOP**; tables scroll horizontally inside their pane; raw-buffer columns hidden |

## 7. Themes

Every concept ships dark and light sets with the same token names. Safety colours are tuned separately per theme to keep contrast.

**Decision (owner, 2026-12-21): dark is the default, and any user can switch to light.** The switch is in three places:
- a top-bar button (shows "Light" while dark is active);
- `Shift+T`;
- Settings → Workspace → Theme.

The choice is stored per user (per browser locally; per account in hosted mode) and persists across reloads. The operating-system preference is not used to override the default.

## 8. Keyboard and accessibility

Measured by `prototype/probe_a11y.py` (`evaluation/a11y_probe.json`):

| Check | A | B | C |
|---|---|---|---|
| Visible focus ring (2 px) | ✔ | ✔ | ✔ |
| `Ctrl K` opens the palette; `g`+key navigates | ✔ | ✔ | ✔ |
| Record opens the typed-authorization dialog; Escape cancels without recording | ✔ | ✔ | ✔ |
| Enter on the focused STOP stops the run | ✔ | ✔ | ✔ |
| Controls without an accessible name (8 pages) | 0 | 0 | 0 |
| JavaScript errors | 0 | 0 | 0 |
| Tab presses from page start to the enabled STOP | 12 | 12 | 12 |

The last row is a finding: STOP is reachable but not first. The production backlog (08 §5) adds STOP to the skip-link menu. It also needs a documented global stop shortcut, which must be reviewed with the safety owner before adoption.

Also provided:
- a skip link;
- landmarks (`header`, `nav`, `main`, `aside`);
- `aria-current` on navigation;
- `aria-pressed` on the preset switch;
- glyph + text for every status (never colour alone);
- reduced motion: transitions off, and the simulated stream redraws once a second instead of four times; it stops on STOP.
