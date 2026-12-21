# 02 · Three visual concepts

All three concepts run in the same prototype (`prototype/index.html`), on the same components, data and information architecture. Switch between them with the dark *Prototype controls* bar at the bottom (not part of the design), or with `?concept=a|b|c&theme=light|dark&preset=learn|workbench|research`.

Each concept differs in **type, density, colour and chrome layout**, not in function. This keeps the comparison fair, and it means the winning concept can be adopted as a token set plus a shell rather than a rewrite.

References were used for *posture*, not branding:
- Saleae Logic: channel lanes, run state in the chrome.
- Fusion 360: browser tree plus properties inspector.
- Linear: keyboard-first navigation and command palette.
- Grafana: dense dark panels, stat tiles that are numbers, not decoration.

Rules shared by all three:
- no gradients;
- no decorative cards;
- headings sized for scanning, not for marketing;
- numbers in a tabular monospace;
- every status as glyph plus text;
- the **stop**, **RF** and **simulated** colours mean the same thing in every concept.

| | A · Bench | B · Drafting | C · Console |
|---|---|---|---|
| Idea | Instrument panel next to the hardware | Engineering drawing / CAD browser | Keyboard-first research tool |
| Default theme | Dark (light provided) | Light, paper with blueprint grid (dark provided) | Light (dark provided) |
| Chrome | 56 px icon rail · 300 px live inspector (run state, instruments, RF bay, clocks) | Top menu as workspace tabs · 250 px project tree · 290 px properties inspector | 236 px labelled sidebar with `g`+key hints · project switcher in sidebar · command palette |
| Type | 13 px base, uppercase micro-labels, mono data | 13.5 px base, uppercase headings with tracking, hairline rules | 14 px base, sentence-case labels, quieter hierarchy |
| Shape | radius 3, flat panels | radius 0, 1 px hairlines | radius 6–8, pill statuses |
| Accent | amber (signal) | blueprint blue | teal |
| Median table row (1440 px, inventory) | 26 px | 29 px | 34 px |
| Best for | Operators at the bench during capture | Researchers navigating many related objects | Mixed audience; learners and researchers |
| Risk | Icon rail is less discoverable; dark-first can be hard in bright labs | Two persistent side panels squeeze the view below ~1300 px; uppercase reduces readability of long labels | Lower density; at tablet width the sidebar collapses to icons |

Measured figures are in `evaluation/density_probe.json`.

## A · Bench

![A dark overview](evaluation/screenshots/a-dark-desktop-overview.png)

- **What it says.** "This is an instrument." The right-hand inspector is the bench: what is running, which instruments are connected and in what mode, which RF-capable devices are physically present, and the clock-domain caveat. It stays on every page, so state is never more than a glance away.
- **Where it works.**
  - Live capture, with dark lanes in the Saleae style and a dense frames table (`a-dark-desktop-capture-live.png`).
  - The relationship map in the inventory (`a-dark-desktop-inventory-rel.png`).
- **Where it struggles.**
  - Nav icons alone need hover or labels to learn.
  - The light theme is a compromise (dark chrome on light content).
  - Long research reading (evidence chains) is tiring at 13 px in dark.

## B · Drafting

![B light project](evaluation/screenshots/b-light-desktop-project_P-ALIGN.png)

- **What it says.** "This is a drawing set." There is a persistent project browser tree (project → devices, captures), workspace tabs across the top, and a properties inspector.
- **Where it works.** Objects and their relationships are always visible, so it fits project dashboards and evidence tracing well. The firmware library reads like a parts list (`b-light-desktop-firmware.png`).
- **Where it struggles.**
  - Below 1180 px both side panels collapse, and the tabs must scroll horizontally (12 destinations).
  - The blueprint grid adds texture that some will find noisy behind tables.
  - Uppercase headings cost readability for learners.

## C · Console

![C light overview](evaluation/screenshots/c-light-desktop-overview.png)

- **What it says.** "This is a fast tool you learn once." It has a labelled sidebar grouped as Lab / Bench / Data / Library, with keyboard hints beside every item; a command palette (`Ctrl K`) that reaches every page, project, device, capture and finding; and the project switcher at the top of the sidebar.
- **Where it works.**
  - Discoverability: everything is named.
  - The Learn preset and the assistant read like documents, not panels.
  - The gentlest step up for new users while staying fast for experts.
- **Where it struggles.**
  - It is the least dense (34 px rows).
  - Without an always-on inspector, run state relies on the top bar and status bar. These are present, but less rich than A's inspector.

## Shared across the concepts (unchanged by concept)

- **Top bar.** Product, project, `Sessions RECEIVE-ONLY` scoped claim, search/palette, Learn/Workbench/Research presets, run state, and a **STOP that is always present** (disabled and outlined when idle; solid red while anything runs).
- **Status bar.** Instrument connections, the clock-domain reminder, data location and the prototype notice.
- **Phone (390 px).** The top bar keeps brand, run state and STOP. A bottom tab bar (Overview, Projects, Capture, Inventory, More) replaces the side navigation. This fixes the current app's unreachable phone navigation (inventory §4).

The full screenshot matrix is in `evaluation/screenshots/`: 3 concepts × light/dark × desktop/tablet/phone × 18 views, plus presets.
