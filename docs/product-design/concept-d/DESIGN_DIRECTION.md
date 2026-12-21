# Design direction: Concept D · Protocol Lab Bench

**Selected by the owner, 2026-12-21:** Concept A (Bench) as the shell, with the strongest usability elements of Concept C and selected organisational elements of Concept B. Concepts A, B and C are preserved unchanged on `design/protocol-lab-product-modernization` (`docs/product-design/prototype/`). Concept D lives on `design/concept-d-protocol-lab-bench`.

## 1. What D takes from each concept

| From | Kept |
|---|---|
| **A · Bench** | Compact instrumentation look; amber accent; dark default; dense mono data; **persistent bench panel** (instruments, firmware, capability, configuration, RF/control state, recording, clocks, integrity, recovery); clear separation of navigation, workspace and hardware state |
| **C · Console** | Labelled navigation with icons and `g`+key hints, grouped (Lab · Experiment · Bench · Research · Learn), **collapsible** (`[` or «); clean light theme; approachable one-primary-action stages |
| **B · Drafting** | Hierarchical project organisation (protocol → project → subject, instrument, firmware, questions, candidates, runs, evidence); relationships. **Not** the blueprint grid as a page background: grids only inside plots and timelines (`.plot`) |

Light and dark share one token set (`d.css`; the existing `ux/tokens.css` is loaded unchanged underneath). The theme follows the owner's decision: dark default, per-user switch (top bar, `Shift+T`), persisted. The bench panel is **resizable** (drag or arrow keys, 240–560 px) and **collapsible** (`]`). Control state and STOP CONTROL never collapse: they live in the top bar and the boundary strip.

## 2. Consequential decisions

| ID | Decision | Why |
|---|---|---|
| D-01 | **Single-instrument first.** Every core workflow runs on one module; optional instruments are discovered and add lanes. Absence is "none (not required)", never an error | owner requirement 2026-12-21 |
| D-02 | Two-receiver alignment moves to "Multi-instrument (optional)" in Research. All limitation tiles are always visible. Its candidate failed independent acceptance: no result is evidence, and none drives an action | owner; acceptance outcome |
| D-03 | **STOP is labelled "STOP CONTROL"** and explains that it ends computer control and reverts to EdgeTX. The RF-off route (EdgeTX External RF off or radio power) is stated permanently in the strip | protocol 1 `STOP` reverts; it does not switch RF off (CONTROL_PROTOCOL §2, §5, §6) |
| D-04 | Run types are explicit. **Radio-selected** (EdgeTX receiver number; works with R2 today, includes the bind path) and **computer-applied flight start** (protocol 1; no bind). Computer-initiated bind and arbitrary parameters are shown as planned | protocol 1 never binds; a radio bind revokes control |
| D-05 | Readback = STATUS (BR-3 states) **plus** the `IDENT` log record compared with the firmware derivation of identity, CRC and hops | gives real identity verification with today's firmware |
| D-06 | The candidate editor models all 11 roadmap parameters, gated per field by discovered capability. Arbitrary candidates are allowed and saved but never applied or rounded to a preset | requirement for arbitrary identities without overstating firmware |
| D-07 | Results never reduce to pass/fail: 11 observations with sources, the `p51_decide` verdict and its "does not establish" list | brief §7 |
| D-08 | Existing guidance components are reused byte-for-byte; `upl-instr/1` is extended additively | UX branch is already merged; preserve, do not duplicate |
| D-09 | The production Workbench drives `p51ctl_link`; the prototype's `MockModule` is a design stand-in, never shipped | do not invent the hardware interface |
| D-10 | Value provenance tags on the bench panel: REPORTED, INFERRED, STALE, HOST, OPERATOR, SIM | distinguish hardware-reported from inferred, stale and simulated state |

## 3. Colour means something

Colour is used only for:
- state: ok, warn, bad, info;
- confidence: finding states, observation values;
- safety: RF/control-armed orange, STOP red, simulated purple dashed;
- the accent, for selection and the one primary action.

Every status has a glyph and text. All Concept D token pairs are checked by the same contrast script approach as A/B/C; the dark set is Concept A's (all pairs pass).

## 4. Screens

| Screen | File |
|---|---|
| Laboratory overview | `screenshots/01-overview.png`, `29-overview-light.png` |
| Workbench: disconnected → connected/capabilities → validated → applied → verified | `02`–`06` |
| Workbench: readback mismatch · APPLY unanswered · connection lost · radio revoked · R2 logger-only | `07`–`11` |
| Candidates · editor (preset · custom blocked · planned capability) | `12`–`15`, `30` |
| Comparison | `16` |
| Live capture (one module · with an optional instrument) | `17`, `18`, `31` |
| Result and evidence | `19` |
| Multi-instrument (optional) / alignment presentation | `20` |
| State model and safety interactions | `21` |
| Instruments · Firmware · Projects | `22`–`24` |
| Learn (existing guidance components) · Workbench in Learn / Workbench modes | `25`–`27` |
| Light theme · tablet · phone | `28`–`34` |
