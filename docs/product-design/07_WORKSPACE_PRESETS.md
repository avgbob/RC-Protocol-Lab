# 07 · Workspace presets: Learn, Workbench, Research

Presets change **what is shown first**, never what is possible or what is safe. They are one switch in the top bar (`aria-pressed`), stored per user. Switching keeps the current project, page, selection and any running capture, because preset state is separate from project state (`S.preset` vs `S.project`/route in the prototype).

| | Learn | Workbench | Research |
|---|---|---|---|
| For | New users, students, contributors | Operators at the bench | Researchers and reviewers |
| Navigation | Overview, Projects, Live capture, Experiments, Analysis, Inventory, Protocols, Assistant, Settings | adds Workbench, Firmware | adds Evidence (all 12) |
| On pages | Plain-language "learn" callouts explaining each page; guided activities on Overview; simulated sources first | Instrument and preflight emphasis; hardware check | Levels (MEASURED/DERIVED/INFERRED), raw-buffer columns, provenance chains |
| Hidden (not removed) | firmware library, evidence board, raw columns | evidence board, raw columns | learn callouts |
| Safety chrome | identical | identical | identical |

Implementation (prototype):
- `body[data-preset]`, with the classes `.p-learn`, `.p-work` and `.p-research`;
- `learn` hides `.p-research` and `.p-work`;
- `workbench` hides `.p-research`;
- `.p-learn` is shown only in Learn.

A hidden destination is still reachable by URL and from the command palette, so a link from a teammate never breaks.

Screens:
- `preset-learn-*-overview.png`, `preset-workbench-*-overview.png`, `preset-research-*-overview.png`;
- `preset-learn-c-capture.png`, `preset-workbench-c-experiments.png` and the other per-page shots.

**Never preset-dependent:**
- STOP;
- the receive-only claim;
- typed authorizations;
- physical prerequisites;
- RF zone styling;
- SIMULATED labels;
- the assistant's tool boundary.
