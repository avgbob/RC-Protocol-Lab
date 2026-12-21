# Design review gate

**Status: STOPPED at the gate. Production implementation has not started.**

## Delivered

- Phase 1: inventory of the current interface (16 surfaces, components, duplicates, missing states, accessibility, IA, safety controls) with 53 screenshots.
- Phases 2–6:
  - three concepts on one design system;
  - information architecture;
  - inventory system;
  - project and evidence design;
  - presets.
- Phase 7: offline interactive prototype covering:
  - all 12 destinations;
  - 3 concepts × light/dark;
  - desktop, tablet and phone layouts;
  - 3 presets;
  - 105 screenshots, with no JavaScript errors.
- Phase 8: evaluation with measured contrast, keyboard and density data; recommendation; migration plan M0–M7; backlog PD-01…PD-21.

## Constraints check

| Constraint | Status |
|---|---|
| Existing UX implementation preserved | No file outside `docs/product-design/` changed on this branch |
| Firmware, RF, serial contracts, experiment engines, safety logic | Untouched |
| STOP, authorization boundaries, evidence contracts, hardware safety | Preserved in every concept (inventory §7); none weakened; prototype keeps typed sentences exactly |
| Offline / self-hosted / cloud-assisted | Prototype is plain HTML/CSS/JS, no external requests; migration adds no framework or service |
| Not merged into takeover | Not merged |
| Incremental commits and pushes | Yes |
| Simulated data identified | Every simulated datum tagged SIMULATED; prototype bar states it |

## Decisions recorded

- 2026-12-21: **dark theme by default; users can switch to light** (top bar, `Shift+T`, Settings; persisted per user). The prototype now implements it.

## Decisions requested

1. Approve the direction (recommended: **C Console base + A bench inspector + compact density option**), or choose another.
2. Global STOP shortcut: yes or no, and which key (safety owner).
3. Collection storage: presentation layer over the existing format (recommended), or a new project store.
4. Approve starting M0 (token swap) and M1 (shared header with STOP). M1, M2 and M7 require independent review because they touch safety-visible controls.

No production work starts until these are answered.
