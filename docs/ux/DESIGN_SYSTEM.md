# Design system

Files: `hopdiag-ng/app/ux/tokens.css` (tokens and instruction components) and `ux/app.css` (application chrome). One
stylesheet pair serves `ui.html`, `p51.html` and `guide.html`. Static assets are served at `/ux/<name>.(js|css)` from
`app/ux` only (filename whitelist). There is no build step and no framework.

## Tokens

* **Type:** Segoe UI / system-ui, with Cascadia Mono / Consolas for code. 15 px base. Scale is xs .75, sm .875, md 1,
  lg 1.25 and xl 1.75 rem. The bench instruction size is `clamp(2.2rem, 5.2vw, 4.6rem)`, which is about 70 px at
  1920 px wide and readable at roughly 2 m.
* **Spacing:** 4/8/12/16/24/32 px. Radius: 6 and 10 px.
* **Targets:** 34–40 px on the desk; at least 64 px in focus mode (`--upl-hit-bench`).
* **Colour:** surface/ink/line/accent plus semantic ok, warn, bad, info, sim (purple for SIMULATED and PRACTICE) and
  rf (red for RF-capable controls). Light and dark themes follow the OS; `<html data-theme>` overrides.

## Status component `.st`

Every status has a glyph **and** text, so colour is never the only cue: ✔ ok, ▲ warn, ✖ bad, ● info, ○ idle,
◇ simulated, ⚡ RF-capable, ⏺ recording. Legacy `.badge` classes are restyled with glyphs for the states that matter
(ok/bad/warn).

## Rules

1. **Claims are scoped.** "Sessions RECEIVE-ONLY" in the app bar; any page or section that can transmit carries
   `.st-rf` and `.rfzone`.
2. **Action order is fixed:** answer actions (Done, Skip, Retry) on the left, then Focus/Pause, then a spacer, then
   Stop on the far right, shown as destructive with a ■ glyph.
3. **One primary button per state:** the valid next action. All others are secondary.
4. **Raw data is opt-in.** Operators see key/value text; JSON goes under "technical details".
5. **Simulated and practice states are always banner-labelled** in purple with a hatched pattern.
6. **Requested vs measured.** Graphics of requested actions are captioned "not measured". Live values say
   "reported by the application".
7. **Motion:** the only animation is the stick demonstration. `prefers-reduced-motion` turns it into a static
   start + arrow + target.
8. **Focus:** visible focus ring (amber or yellow). Programmatic focus on `<main>` draws no ring. Dialogs trap Tab
   and close on Esc.

## Components

App bar (`.appbar`), card, status, buttons (primary, `.sec`, `.dang`, `.btn-stop`, `.btn-bench`), forms, tables,
action bar, stop bar, section index, key/value list (`.kv`), notes (`.note`, `.warn`, `.err`), transmitter graphic
(`.tx-*`), action card (`.act`), focus mode (`.focus`), practice banner. A live reference of every instruction
component in each state is at `/guide` → "Component reference".
