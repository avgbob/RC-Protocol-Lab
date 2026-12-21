# Experiment Workbench

The immediate deliverable. It is built around this sequence:

**connect → identify firmware → discover capabilities → stage candidate → validate → authorise → apply → verify readback → run → record → compare → next candidate.**

It needs **one** compatible module. Prototype: `concept-d/index.html#/workbench`. Screenshots: `screenshots/02–11, 26–28, 32–33`.

## 1. Layout

| Region | Content |
|---|---|
| Top bar | Project, Learn / Workbench / Research, theme, control state, **STOP CONTROL** |
| Boundary strip | Operating boundary (see INTERACTION_STATE_MODEL §2) and the RF-off sentence |
| Pipeline | 12 stages. Each is done only when module evidence proves it; *blocked* when evidence contradicts. Any stage can be opened to read it |
| Queue (left) | Candidates in run order, with status (queued, active, done, blocked, skipped, failed) and how each is realised ("USB preset RX04", "EdgeTX RX04", "needs firmware change"); Pause / Skip / Retry; history kept |
| Stage panel | Only the current stage's action. One primary button. Structured operator guidance (`upl-instr/1` cards) where a person must act |
| Requested vs reported | Field-by-field table: preset, effective, restart pending, staged (c4), cfg hash, identity, CRC, hops; with sources |
| Transaction log | Research mode: every host line and every `Z`/`P` line verbatim, with checksums |
| Bench panel (right) | Persistent; resizable (drag or arrow keys) and collapsible (`]`). Control state and STOP stay in the top bar when collapsed |

## 2. Run types

| Run type | Firmware | What it tests | Available |
|---|---|---|---|
| **A. Radio-selected run** | R2, c2, c4 | Any of RX00–RX09, including the bind path (A0/ACK/A1, listen, grid, power-down) and reconnect presets. The operator sets the EdgeTX receiver number and presses Bind; the app records read-only, checks `IDENT` and runs `p51_decide` | **Now**, with R2, through the existing read-only recorder |
| **B. Computer-applied flight start** | c2 / c4 | A preset's identity and hops, applied over USB, running flight without a bind (protocol 1 never binds). Answers questions like Q-RECON and "does a bound receiver respond to identity X" | After USBCTL3 acceptance and authorised bench validation |
| **C. Computer-initiated bind** | planned `BIND START\|STOP` | A computer-chosen candidate through the bind path | Needs firmware |
| **D. Arbitrary parameters** | planned `PARAM` | Any `bind_identity`, timing, A1 behaviour | Needs firmware and safety review |

The pipeline adapts to the run type. Under R2, stage 6 becomes "select the preset at the radio", with a `upl-instr/1` card giving the receiver number and Option.

## 3. Candidate editor (schema-driven)

- **Fields.** All 11 parameters from `PARAMETER_ROADMAP.json`, grouped as Identity, Bind behaviour, Operational timing and Hopping. Each shows:
  - its range or format;
  - its value in the base preset;
  - a **manual override** marker when changed;
  - a capability badge for the selected firmware: VIA PRESET, VIA EDGETX RX, FIXED (R2) or PLANNED.
- **Derived values** use the firmware's algorithm: flight address, CRC-8, hop row = (id0+id1+id2) mod 5, hop order = sum & 3, channels, and the exact `IDENT` record expected.
- **Validation:**
  - ranges and formats;
  - roadmap incompatibilities I-1…I-3;
  - a safety-review warning for `bind_identity` and `op_slot_us`;
  - a warning when id1 ≠ 00, because R2 never varies it;
  - **applicability**: either the exact preset that realises the candidate, or the list of fields that need firmware.
- **Arbitrary candidates are allowed.** One that no preset realises is saved, compared and queued as *blocked*, never silently approximated by the nearest preset.
- **Other features:**
  - duplicate, reset to base preset, import/export JSON;
  - revision history with author and provenance (VERIFIED for preset imports, OPERATOR, SIMULATED);
  - associated questions/hypotheses.
- **Schema-driven.** The field list, ranges, defaults and rules are data (`PARAMS`, `INCOMPATIBLE` in `model.js`, to become a JSON schema). A protocol is added by adding its schema, derivation function and capability mapping, not by rewriting the editor.
- **Capability view switch.** The same candidate can be inspected against R2, c2, c4 or the planned protocol, so an operator sees what a future firmware would unlock without it being offered as operational.

## 4. Candidate comparison and queue

- **Comparison.** Side by side; differing parameters highlighted; derived hop row and channels; applicability per firmware.
- **Outcomes.** Full observation sets per candidate; **no pass/fail column**.
- **Queue.**
  - Pause, resume, retry, skip.
  - Failed, inconclusive and blocked candidates stay in history.
  - Operator observations are attached per run.

## 5. Result model (never a binary pass/fail)

Each run records these observations, each with its evidence source:

| Observation | Source |
|---|---|
| Configuration applied | `APPLIED_RXnn` reply |
| Readback verified | STATUS + `IDENT` |
| Acquisition activity | log `A0_SEND`, `ACK_EMPTY` |
| Confirmation activity | log `A1_SEND`, `A1_REPLY` (50/51) |
| Operational RF replies | log `OP_REPLY` |
| Physical binding confirmed | operator |
| Control response confirmed | operator |
| Telemetry observed | no decoder on this path today → "not applicable" |
| Experiment aborted | host |
| Evidence incomplete | recorder (`LOG_OVERFLOW`, `SESSION` loss accounting) |
| Result inconclusive | analysis |

Values: OBSERVED, NOT OBSERVED, NOT APPLICABLE, NOT RECORDED.

The run then shows the real `p51_decide` verdict (`OPERATIONAL_REPLIES_AFTER_BIND`, `NO_BIND_FLIGHT_NO_REPLIES`, `REPEAT_A1_TIMING_BROKEN`…), followed by its own list of what the verdict **does not establish** (copied from `p51_decide.CAVEATS`). The page states that RF activity, TX_DS, an ACK or a receiver reply alone never count as binding.

## 6. Evidence package per run

Each run's package holds:
- firmware SHA-256 and source commit;
- instrument identity;
- the candidate (canonical JSON and revision);
- STATUS and `IDENT` readback, verbatim;
- capture settings;
- the transmitter configuration (BR-1, already persisted per collection by the takeover);
- the raw `usb.raw` and its SHA-256 (immutable);
- the analysis version (`p51_decide` at commit), versioned separately;
- operator observations;
- known limitations, including "single instrument: on-air transmission not independently observed".

## 7. Operator guidance: extending `upl-instr/1`

The existing schema (`OPERATOR_GUIDANCE_SPEC.md`) already carries `settings` (radio settings), `steps` (numbered, with `safety` flags) and `stage`. The prototype renders the candidate workflow with the **unchanged** `guidance.js` card: radio settings, the P/M/R/F preparation steps and the observation prompt.

Proposed **additive** fields (unknown keys are ignored by today's renderer; the `text` fallback is always kept):

| Field | Purpose |
|---|---|
| `source.kind: "candidate-run"` | `{candidate, revision, run, stage}` |
| `confirmations` | keys only (`["P","M","R","F"]`), rendered from the server's texts; the card never ticks them |
| `observe` | `[{id, question, answers:["yes","no","not checked"]}]`, so answers become OPERATOR observations in the run record |
| `requires` | evidence gates that must be true before the card can be acted on (e.g. `readback: "verified"`) |
| `radio` | expected EdgeTX settings (`rx_num`, `option`, `autobind`) for radio-selected runs, cross-checked against STATUS `tx=` and `opt=` when the firmware reports them |

Focus mode, the 600 ms re-arm guard, audio cues and the cue log apply unchanged.

## 8. Single-instrument operation

Every stage above uses only the primary module:
- its own control replies;
- its own STATUS;
- its own diagnostic log (`IDENT`, `A0`, `A1`, `OP_REPLY`).

Optional instruments only add lanes to Live capture and an "independent on-air observation" line to the evidence package. Their absence is shown as "none (not required)", never as an error or readiness failure.

The limits a second instrument would remove are stated honestly:
1. On-air transmission is not independently observed: the module logs what it intended to send.
2. A stock transmitter and its aircraft cannot be passively captured while the module transmits.
3. Passive capture of a stock transmitter needs the receive-only `hdng-rx` image, a different flash from the control module.
4. Cross-receiver timing needs a second instrument.
