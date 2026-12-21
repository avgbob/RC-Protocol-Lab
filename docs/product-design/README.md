# Protocol Lab: product design and UX modernization

Branch `design/protocol-lab-product-modernization`, from `claude/unified-protocol-lab-takeover` @ `fca1a7d`.

This is **design work only**:
- no production code was changed;
- no firmware, RF, serial, experiment-engine or safety-logic change;
- not merged anywhere.

The work stops at the design review gate (`REVIEW_GATE.md`).

| Doc | Phase |
|---|---|
| [01_INVENTORY.md](01_INVENTORY.md) + `inventory/screenshots/` (53) | 1 · Complete inventory of the current interface |
| [02_CONCEPTS.md](02_CONCEPTS.md) | 2 · Three visual concepts: A Bench, B Drafting, C Console |
| [03_DESIGN_SYSTEM.md](03_DESIGN_SYSTEM.md) | 2 · Tokens, type, spacing, colour, icons, density, responsive, themes, keyboard, accessibility, components |
| [04_INFORMATION_ARCHITECTURE.md](04_INFORMATION_ARCHITECTURE.md) | 3 · Primary vs contextual navigation; mapping of the 16 current surfaces |
| [05_INVENTORY_SYSTEM.md](05_INVENTORY_SYSTEM.md) | 4 · Hardware inventory |
| [06_PROJECTS_AND_EVIDENCE.md](06_PROJECTS_AND_EVIDENCE.md) | 5 · Project dashboards, finding states, provenance trace |
| [07_WORKSPACE_PRESETS.md](07_WORKSPACE_PRESETS.md) | 6 · Learn / Workbench / Research |
| `prototype/` + `evaluation/screenshots/` (105) | 7 · Interactive prototype |
| [08_EVALUATION.md](08_EVALUATION.md) | 8 · Comparison, recommendation, migration plan, backlog |

## Running the prototype

Open `prototype/index.html` in any browser. It needs no server and no network, and it uses no framework or external fonts.
- The dark bar at the bottom switches concept and theme.
- The top bar switches preset.
- URL parameters: `?concept=a|b|c&theme=light|dark&preset=learn|workbench|research`.

Data:
- Every datum is tagged VERIFIED (cites a repository file), OPERATOR, INFERRED or **SIMULATED**.
- The live stream, the assistant's replies and the F-35 example project are SIMULATED.
- Nothing connects to hardware.

## Reproducing the evidence

All scripts need Playwright and Chrome/Chromium.

```
python3 prototype/shoot.py OUT            # 105 screenshots; fails on any JS error
python3 prototype/contrast.py             # WCAG contrast for every concept/theme → evaluation/contrast.json
python3 prototype/probe_a11y.py           # keyboard, dialog, STOP, accessible names → evaluation/a11y_probe.json
python3 prototype/probe_density.py        # current app vs concepts → evaluation/density_probe.json
```
