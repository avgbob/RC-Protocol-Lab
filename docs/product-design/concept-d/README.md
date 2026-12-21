# Concept D · Protocol Lab Bench

Branch `design/concept-d-protocol-lab-bench`. Built from `design/protocol-lab-product-modernization` @ `1d4432f`, which preserves Concepts A/B/C. Firmware facts are read from `claude/unified-protocol-lab-takeover` @ `d1b3e9a`.

Design only:
- no production file changed;
- no firmware change;
- no flashing, no RF, no merge.

## Open the prototype

Open `index.html` in any browser. It works offline, with no server and no framework.
- Start at **Workbench**: open the port (simulated), stage, validate, authorize, apply, read back, run.
- The **Research** mode shows the verbatim protocol log and a "Simulate a fault" panel.
- The dark bar at the bottom toggles an optional instrument and the bench panel.
- Keys:
  - `g` + letter navigates;
  - `[` collapses the navigation;
  - `]` collapses the bench panel;
  - `Shift+T` switches the theme.
- Deterministic states for review: `?script=connected|validated|applied|verified|mismatch|noreply|live|lost|txchange`, `&fw=R2|c2|c4|P2`, `&theme=light`, `&preset=learn|workbench|research`, `&optional=1`.

Everything the prototype "does" is SIMULATED by `model.js` (`MockModule`). It is a design stand-in, not the protocol model; the production GUI must use `hopdiag-ng/host/p51ctl_link.py`.

## Documents

| Document | Contents |
|---|---|
| [DESIGN_DIRECTION.md](DESIGN_DIRECTION.md) | A+C+B synthesis, decisions D-01…D-10, screen index |
| [EXPERIMENT_WORKBENCH.md](EXPERIMENT_WORKBENCH.md) | Pipeline, run types, candidate editor, comparison, queue, result model, evidence, `upl-instr` extension, single-instrument operation |
| [RUNTIME_CAPABILITY_MAPPING.md](RUNTIME_CAPABILITY_MAPPING.md) | Recovered parameter schema, firmware × parameter capability, the 10 preset rows with derived identity/CRC/hops/hash, firmware dependencies |
| [INTERACTION_STATE_MODEL.md](INTERACTION_STATE_MODEL.md) | 17 transaction states with their evidence, operating boundaries, safety interactions |
| [GUI_MIGRATION_INVENTORY.md](GUI_MIGRATION_INVENTORY.md) | Three sources and their ancestry, BR status, reuse/adapt/replace, gui-refinement change by change |
| [REGRESSION_PRESERVATION_PLAN.md](REGRESSION_PRESERVATION_PLAN.md) | Baseline (10 suites + BR-7 package, all passing at `d1b3e9a`), new tests T-1…T-11 |
| [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) | Shortest path S1→S2→S3, items by readiness, single-instrument review, dependencies |

Evidence files:
- `screenshots/` (34);
- `regression_baseline_d1b3e9a.txt`;
- `contrast.json`;
- `vendor/SOURCE.txt` (hashes of the unchanged reused components).

Tools: `shoot.py` (fails on any JS error) and `contrast.py`.
