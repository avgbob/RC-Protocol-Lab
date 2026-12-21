# Implementation roadmap

**Goal:** one module, one firmware flash, one GUI, multiple configurable identity candidates, reproducible experiments.

## 1. The answer: the shortest reliable path

| Step | What | Depends on | Delivers |
|---|---|---|---|
| **S1. Now** | Build the Workbench in the working app (W1–W4 below) against `p51ctl_link.ModelTransport` (the protocol-1 model, simulated). Ship **run type A**: radio-selected candidates RX00–RX09 with R2. The GUI plans the queue, gives the `upl-instr` card ("set receiver number 04, Option 0, press Bind"), records read-only with the existing recorder, verifies `IDENT`, runs `p51_decide` and compares | nothing new: the R2 image, recorder, `IDENT` and `p51_decide` already exist | A GUI-managed identity-candidate campaign over the 10 presets, including all bind-path variants, on **one module and the R2 flash**. Physical sessions still need the operator's bench authorization |
| **S2. When USBCTL3 c4 is accepted** | Run the bench validation already prepared (`FIRST_HARDWARE_TEST.md`, `HARDWARE_VALIDATION_PLAN.md` U/T steps, aircraft off). Then switch the Workbench transport from `ModelTransport` to `SerialTransport` behind the existing gates. Ship **run type B**: computer-applied presets, verified by STATUS + `IDENT` | independent acceptance of c4; operator authorization for hardware; bench results | The first **GUI-applied** identity candidate: one flash (c4), no recompiling, no EdgeTX edits between candidates. Flight start without bind only |
| **S3. Firmware milestone E** | `PARAM bind_identity` (and the other 10 parameters) as specified in CONTROL_PROTOCOL §6/§7 and `PARAMETER_ROADMAP.json`. Add `BIND START\|STOP`, or a reviewed `init_preset` rule, so a computer candidate can go through a bind | safety review (`bind_identity`, `op_slot_us`); implementation; independent acceptance; hardware validation | **Arbitrary identities and bind-path parameters from the GUI.** The editor already models them, so this is a capability flag flip plus tests |
| Optional interim | Extend `p51_configs[]` with more rows (the EdgeTX receiver number goes past 9) holding a planned candidate set. Protocol unchanged; `pr=` reports the range | build-fidelity gate, review, acceptance | More candidates per flash without protocol work. Worth it only if S3 is far away |

The critical path is S1 → S2 → S3. Two-receiver alignment, cross-instrument calibration and automatic retuning are **not** on it.

## 2. Work items by readiness

### Existing implemented functionality (keep)

- Protocol-1 host layer with BR-3 states (`p51ctl_link`) and the simulated experiment (`p51ctl_experiment`, `control_sim_job`).
- P51 read-only recorder, replay, analysis (`p51_decide` verdicts and caveats), step workflow.
- Guidance (`transmitter.js`, `instructions.js`, `guidance.js`), Practice, focus mode, audio, cue log.
- BR-1 transmitter persistence; BR-7 package (verified, 2318 files).
- Server refusals and authorization; UX-23; persistent stop bar.

### Existing functionality requiring migration (Concept D shell; no behaviour change)

| ID | Item | Notes |
|---|---|---|
| M0 | Concept D tokens as a theme in `ux/tokens.css`; dark default + per-user switch | no layout change |
| M1 | One top bar + boundary strip + labelled collapsible nav across `ui.html`, `p51.html`, `guide.html`; STOP CONTROL persistent | safety-visible: separate review |
| M2 | Persistent bench panel fed by existing endpoints (`/api/state`, recorder status, `control_sim_job`) | value tags REPORTED / INFERRED / STALE / SIM |
| M3 | P51 step workflow → Experiments queue (keeps the refinement's active-step accordion) | |
| M4 | Results page split, observation matrix, verdict + caveats | |
| M5 | Projects hierarchy over Collections (presentation only; storage unchanged) | |
| M6 | In-page approval dialog (BR-4 rule) | needs the primary session's agreement |

### Can be implemented immediately (simulated or mocked, no firmware dependency)

| ID | Item |
|---|---|
| W1 | Candidate store: JSON schema from `PARAMETER_ROADMAP.json` + preset rows; import/export; revisions; provenance |
| W2 | Derivation + validation module (Python, next to `p51ctl_link`): firmware-exact identity, CRC, hops, cfg hash; I-1…I-3; applicability per CAPS. Unit tests T-4/T-5 |
| W3 | Workbench pipeline over `p51ctl_link` + `ModelTransport` (variant c2; c3x available). Requested-vs-reported table; `IDENT` check; transaction log |
| W4 | Run type A guidance cards (`upl-instr` additive fields), radio-selected runs with the existing recorder, observation record, evidence package with candidate + readback |
| W5 | Comparison and queue (pause/resume/retry/skip; history) |
| W6 | Instruments page with capability discovery; optional instruments as progressive enhancement |
| W7 | Live capture lanes for one module (module clock), with optional lanes |

### Awaiting USBCTL3 acceptance

| ID | Item |
|---|---|
| A1 | Accept `fw=p51r2c4` in the Workbench (today `p51ctl_link` accepts c4 only with `expect_fw`); show `stg=`; `NEED_HELLO` and `AUTOBIND` messages |
| A2 | A `c4` variant in the Python model, so W3 can be tested against c4 semantics. This is host-only, but coordinate it with the primary session: the model is shared acceptance tooling |
| A3 | `SerialTransport` enabled in the GUI behind the existing gates (today: "a real port would be LIVE-UNVALIDATED and is not wired to the GUI") |

### Requires additional firmware implementation

| ID | Item |
|---|---|
| F1 | `PARAM` for the 11 parameters (validated as a set, hashed, applied at restart, readback + EXPERIMENT record) |
| F2 | Computer-initiated bind (`BIND START\|STOP`) or an `init_preset` change. Today a bind revokes control by design |
| F3 | Optional: larger preset table |
| F4 | Optional: an `IDENT`-equivalent in STATUS, so identity readback does not depend on parsing the log stream or on a log record surviving (logging is on at Option 0 and Option 2, off at Option 1) |

### Requires physical hardware validation

| ID | Item |
|---|---|
| H1 | Protocol-1 bench steps on c4 (U/T steps): reconnect, veto, lease, link watchdog, per-call timing on silicon |
| H2 | Confirm `IDENT` on hardware equals the derivation for all 10 rows (T-4 hardware leg) |
| H3 | Any parameter from F1 before it is offered as operational |

### Optional future enhancements (off the critical path)

- Two-receiver alignment and cross-instrument calibration (its candidate failed independent acceptance; research preserved).
- Automatic retuning; automated hypothesis selection; generalized experiment orchestration (`EXP`); more protocols; BR-2, BR-5, BR-6; contributor recorder restyle.

## 3. Single-instrument review (requirement of 2026-12-21)

| Area | Multi-instrument dependency found | Action |
|---|---|---|
| Firmware roadmap | none: protocol 1, Milestone E and the planned verbs all target the one module | — |
| `CURRENT_HANDOFF` next-work order | Milestone 2 (two-receiver alignment) is listed **before** Milestone E (runtime parameters) | **Recommend reordering:** Milestone E ahead; alignment optional research |
| Experiment engine (`experiment_live.py`) | only the optional step D requires `second_link` ("requires a second verified receive-only instrument") | keep it optional; every other step runs on one instrument |
| Transition-capture definition | option D "two receivers, shared-reference clock alignment", `requires: second receive-only receiver` | stays optional |
| GUI | `ui.html` shows "Second receiver retune" in completed-run details; gui-refinement's alignment panel | move to the optional multi-instrument area; never a readiness item |
| Acceptance requirements | the USBCTL3 checklist and the hardware plan use one module | — |
| Passive observation of a stock transmitter | needs the receive-only `hdng-rx` image (a different flash) or a second instrument | stated as a genuine limitation; not required for candidate testing |

Additional hardware expands what can be observed: independent on-air confirmation, simultaneous stock-link capture, cross-receiver timing. It never decides whether research can be done.

## 4. Dependencies at a glance

```
W1 ─┬─ W2 ─┬─ W3 ─┬─ W4 (run type A, R2) ─────────────► first GUI-managed candidate campaign (S1)
    │      │      └─ W5, W7
    │      └─ A2 (c4 model) ─ A1 ─┐
    │                             ├─ A3 + H1 ──────────► first GUI-applied candidate (S2)
USBCTL3 independent acceptance ───┘
F1 (PARAM) + F2 (bind) + safety review + acceptance + H3 ─► arbitrary identities (S3)
M0 → M1 → M2 … run alongside W*; none blocks S1.
```
