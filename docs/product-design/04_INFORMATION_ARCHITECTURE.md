# 04 · Information architecture

## 1. Model

The current app has one container, the Collection, which is both *the investigation* and *the evidence store*. Equipment, firmware and protocols have no home (inventory §6). The proposed model separates **what you study**, **what you study it with** and **what you found**:

```
Lab
├─ Projects ─────────── question · hypotheses · open questions · findings · next step
│    └─ uses →  Devices (inventory) · Firmware images · Protocol cards
│    └─ owns →  Experiments (plans) → Runs → Captures → Analyses → Findings
├─ Inventory ────────── every physical item (unique asset ID), instruments included
├─ Firmware library ─── every image by hash, with review status and RF capability
├─ Protocol library ─── protocol cards with facts traced to source or capture
└─ Evidence ─────────── all findings across projects, by state, each traceable to raw data
```

A **Capture** is immutable once recorded (SHA-256, never changed). An **Analysis** is a derived view of a capture with its parameters. A **Finding** cites analyses and captures, never the other way round. This preserves the current evidence contracts and makes them navigable.

## 2. Primary navigation (12 destinations, 4 groups)

| Group | Destination | Shortcut | Preset visibility | Purpose |
|---|---|---|---|---|
| Lab | **Overview** | `g o` | all | What is on the bench, what needs attention, safety posture, recent captures |
| | **Projects** | `g p` | all | Investigations and their dashboards |
| Bench | **Workbench** | `g w` | Workbench, Research | Instruments, connections, preflight, hardware check (S7) |
| | **Live capture** | `g c` | all | Receive-only acquisition with lanes and frames (S4, S9, S11 recording) |
| | **Experiments** | `g e` | all | Planned procedures with gates (S8, S11 plans, S12 practice in Learn) |
| Data | **Analysis** | `g a` | all | Capture analysis, compare, reanalyse, log analysis (S5 analysis part, S10) |
| | **Evidence** | `g v` | Research | Findings across projects by state; provenance trace |
| Library | **Inventory** | `g i` | all | Devices, instruments, accessories |
| | **Protocols** | `g l` | all | Protocol cards (S6 capability matrix moves here as "instrument capabilities") |
| | **Firmware** | `g f` | Workbench, Research | Image library by hash; never flashes |
| — | **Assistant** | `g j` | all | Questions over evidence through the existing deterministic tools only |
| — | **Settings** | `g ,` | all | Deployment mode, data folder, accounts (hosted), contributor mode, theme |

The same model drives every concept: A shows it as an icon rail, B as workspace tabs, C as a labelled sidebar. On a phone it becomes a bottom bar (Overview, Projects, Capture, Inventory, More).

## 3. Contextual navigation

These appear only where the object is open. They are **not** in primary navigation:
- **Project dashboard tabs/sections:** findings, open questions, equipment, captures, firmware in use, next step, history.
- **Device detail:** specs (with provenance), firmware history, maintenance and calibration, used in projects, other instances of the same model.
- **Capture → Analysis → Finding:** breadcrumbs, plus a "Derived findings" list on every capture.
- **Experiment stepper:** gates and typed authorizations inside the run.
- **Report:** an *Export → Report* action on a project or session, replacing the unlinked `/report`.
- **Compare:** an action on two selected captures or sessions, rather than a hidden S5 button.

## 4. Persistent chrome (never contextual)

- `Sessions RECEIVE-ONLY` scoped claim.
- Run state and **STOP**.
- Preset switch.
- Search/palette.
- Instrument connection status (status bar).
- Clock-domain reminder (status bar).

## 5. Mapping the 16 current surfaces

| Current | New home | Change |
|---|---|---|
| S1 Collections home | **Overview** + **Projects** | Lab overview becomes the landing page; first-run "simulated transmitter" becomes a Learn-preset activity |
| S2 Collection | **Project dashboard** (question, setup, sessions) + **Inventory** (transmitter guidance becomes a device record) | Equipment leaves the form and becomes reusable records |
| S3 New session wizard | **Live capture** start panel | Same receive-only checklist; source choices unchanged |
| S4 Running session | **Live capture** (running) | STOP moves to the top bar; operator prompts stay in the view |
| S5 Session results | **Analysis/<capture>** + **Evidence** | 6,700 px page split: summary, findings, compare, annotations as sections with anchors |
| S6 Capabilities | **Protocols → Instrument capabilities** | Linked from Workbench preflight |
| S7 Hardware check | **Workbench** | Listing ports never opens them; listen/probe keeps its typed approval in a dialog |
| S8 Guided experiment | **Experiments** | One stepper shape for every plan |
| S9 Acquire | **Live capture** (file replay and Web Serial read-only are source options) | One import entry point with one provenance wording |
| S10 Log analysis | **Analysis → Logs** | Authorization sentence preserved |
| S11 P51 R2 workflow | **Project P-P51** dashboard + **Experiments** (D1–D4/A0 plan) + **Live capture** | Disabled computer-control A0 section stays disabled, inside the RF zone |
| S12 Practice | **Learn preset** across all pages; component reference → Settings → About | |
| S13 Contributor recorder | **Live capture** with contributor mode (Settings) | Shares tokens; its 33 hex colours are removed |
| S14 Report | Export action (contextual) | |
| S15 Hosted sign-in | unchanged, with shared chrome | |
| S16 Agent/MCP | **Assistant** (UI over the same tools) + Settings → Integrations | Forbidden set unchanged |

## 6. Discoverability gains (current hidden features → new location)

| Hidden today | Reachable from |
|---|---|
| `/report` | Export menu on project, session and analysis |
| Contributor recorder | Settings → Contributor mode, then Live capture |
| Compare and reanalyse | Analysis toolbar; palette ("compare A047 A048") |
| Annotations | Analysis frames table |
| MCP tools | Assistant page lists allowed and forbidden tools |
| Alignment evidence | Project P-ALIGN dashboard, Evidence F-2, Overview "Needs attention" |
| Component reference | Settings → About |
