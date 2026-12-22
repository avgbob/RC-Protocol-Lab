# RC Protocol Lab: development coordination (authoritative)

**Owner of this file:** the primary engineering and integration session (Claude, takeover).
**Updated:** 2026-12-21 19:00 ET.
**Status:** this is the **only** roadmap. `CURRENT_HANDOFF.md` records session history; `SINGLE_INSTRUMENT_ARCHITECTURE.md` records the hardware requirement. Older roadmaps (`hopdiag-ng/docs/ROADMAP.md`, the Milestone 2+ list in the handoff) are subordinate. Where they conflict, this file wins.

**Objective.** One compatible MultiProtocol module, one firmware flash, one GUI, arbitrary runtime-configurable identity candidates, controlled experiments, verified configuration readback and reproducible evidence. No second module or Sonoff is required.

## 1. Workstreams: authoritative branch, head, owner, status

All heads were verified on the remote at 18:50.

| Workstream | Branch | Head | Owner | Status |
|---|---|---|---|---|
| **Integration trunk** | `claude/unified-protocol-lab-takeover` | `7f9302e` | primary session | single-instrument architecture integrated; hosted phase 3 and the Codex review merged |
| **Milestone E** (runtime candidates) | `claude/milestone-e-runtime-config` | `6c6dae3` + | primary session | E1/E2 published; E3 (firmware `p51r2e1`) in progress |
| **USBCTL3 acceptance** | `openhands/qwen-usbctl-review` | `c3da4a9` | independent Claude reviewer | reviewing c4 r2; checklist `USBCTL3_ACCEPTANCE_CHECKLIST.md`; **no verdict yet** |
| **GUI functional frontend** (Concept D, Protocol Lab Bench) | `design/concept-d-protocol-lab-bench` | `304adf8` | Concept D session | prototype and docs; schema-driven editor from `PARAMETER_ROADMAP.json`; must move to `rc-lab-candidate/1` (§3) |
| UX integration (source of Concept D) | `design/unified-protocol-lab-ux` | `b8d0cd6` | (completed) | merged into the trunk as `47ad36f` |
| GUI quick refinement, plus alignment v2 authoring | `claude/gui-refinement` | `05154c5` | (completed; the alignment author) | the GUI part feeds Concept D; the alignment part is research (§6) |
| Two-receiver alignment acceptance | `review/two-receiver-alignment-v2-independent-acceptance` | `b11c1b0` | alignment reviewer | **v2 NOT ACCEPTED** (IA-01/IA-03). The reviewer now **moves to independent Milestone E verification** (§5) |
| Independent research verification (IV) | `claude/independent-research-verification` | `76b12e5` (the pin used by the USBCTL review: `7cb16db`) | IV session | frozen reference; its differential predates c3x/c4 rules |
| Upstream scheduler audit | `research/upstream-scheduler-audit` | `9711121` | scheduler auditor | USA-A to USA-D confirmed upstream defects; **not sent upstream**; deferred (§6) |
| Hosted platform | `grok/hosted-platform-phase3` / `codex/hosted-platform-integration-review` | `03b1923` / `9348540` | Grok / Codex | **integrated** (`c7c0d21`, `1596333`); PR #6 is obsolete, not merged |
| `main` | `main` | `45136b9` | operator | untouched; no production merges |

## 2. Firmware images

| Image | fw id | SHA-256 | Status |
|---|---|---|---|
| R2 reference | — | `e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4` | reference (bit-exact rebuild) |
| USBCTL1 c1 | `p51r2c1` | `510b8ec1…` | **superseded for hardware**; refused by hosts |
| USBCTL2 c2 | `p51r2c2` | `5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2` | reviewer: accept **with conditions** (autobind off; no same-write STOP reliance); superseded by c4 if c4 is accepted |
| c3x r1 / r4 / r5 | `p51r2c3x` | `27309597…` / `8ee0df35…` / `84c3d567…` | **rejected**; preserved |
| **USBCTL3 c4 r2** | `p51r2c4` | `1fa0363e06946a96c6a09a2798ee4c207bab3c8e5eb6c93fee81717f3007af8a` | **candidate under independent review**; not accepted |
| c4 r1 | `p51r2c4` | `23c1b078…` | superseded by r2 (bind); preserved |
| TFIX1 | — | `b3be0d35…` | bench-only, hardware pending; separate from all control images |
| TI images (R2, TFIX1, USBCTL2, c3x) | — | see `takeover/timing` | measurement only |
| **Milestone E e1** | `p51r2e1` | *(not yet built)* | development; never to be flashed before both reviews |
| Codex P51_CTRL_1 | — | `769b51ad…` | superseded (TAKEOVER-D2) |

No image is accepted for hardware. Nothing is flashed, and nothing transmits, without the operator's explicit authorization after the gates in §5.

## 3. Shared interfaces and schemas (versioned)

| Interface | Version | Authoritative file | Consumers |
|---|---|---|---|
| USB control | protocol 1, **revision c4 r3** (`fw=p51r2c4r3`, corrective, under independent review; c4 r2 rejected) | `hopdiag-usb-audit/CONTROL_PROTOCOL.md` §3.2 (branch `claude/usbctl3-c4r3-corrective`) | firmware, `p51ctl_link`, bench tools |
| Runtime configuration (Milestone E additions to protocol 1) | **draft 2**: `APPLY <h> BIND <s>` (computer-initiated bind, 1–30 s, within the lease), `CFG` with bind context `bd=` (0 none, 1 computer bind, 2 radio bind), the candidate-lifetime rule (send all 11 SET lines), the hash over stored values (`auto` = 0) | `milestone-e/RUNTIME_CONFIGURATION_CONTRACT.md` (Milestone E branch) | firmware e1, backend, Concept D |
| Candidate | `rc-lab-candidate/1` | `milestone-e/CANDIDATE_SCHEMA.md` | backend, Concept D editor |
| Capabilities | `rc-lab-capabilities/1` | `milestone-e/FIRMWARE_CAPABILITY_SCHEMA.md` | backend, Concept D |
| Workbench backend (HTTP; `emulated` mode runs the compiled image; `serial` refused) | `workbench/1` | `milestone-e/GUI_BACKEND_INTERFACE.md`, code `milestone-e/backend/` | Concept D |
| Capture manifest, registry records | `rc-lab-capture-manifest/1`, `rc-lab-registry-record/1` | `contracts/SHARED_INTERFACE_CONTRACTS.md` | hosted, local app |
| Operator guidance | `upl-instr/1` | `OPERATOR_GUIDANCE_SPEC.md` (UX) | Concept D, experiment engine |
| Instrument capabilities (receive-only) | `hdng-instrument-caps/3` | `hopdiag-ng/host/instruments/caps3.py` | HOPDIAG-NG engine |

**Field names: the roadmap mapped to `rc-lab-candidate/1`.** Concept D's editor uses the roadmap names. The candidate schema is authoritative.

| `PARAMETER_ROADMAP.json` | `rc-lab-candidate/1` | e1 support |
|---|---|---|
| `bind_identity` | `identity.id` (+ `identity.a0`) | yes |
| — | `overrides.crc` / `.row` / `.order` / `.hops` | yes (new) |
| `a1_count` | `bind.a1_count` | yes |
| `post_ack_extra_a0` + `a1_on_a0_grid` | `bind.grid` (both together, as the firmware does them) | together only; split is **not in e1** |
| `a1_listen_window_us` | `bind.listen` (700 µs) | 0 or 700 only |
| `inter_a1_power_down` | `bind.cold_a1` | yes |
| (reconnect presets) | `bind.reconnect` | yes |
| `op_counter_start`, `op_first_hop_index`, `op_seq_flag_initial`, `op_start_delay_us`, `op_slot_us` | — | **not in e1**: scheduler and timing changes need their own justification. Show them as "planned", not as editable |

**Decisions binding on every session:**
- **D1. STOP CONTROL ≠ RF OFF.**
  - STOP, DISARM and every revocation return ownership to the radio. RF continues on the EdgeTX configuration.
  - The firmware has no RF-off verb. RF off is the radio's action: External RF off, or power.
  - The GUI shows them as two different things, and never labels STOP as RF off.
- **D2. No silent identity substitution.**
  - A radio-initiated bind revokes computer control and runs the EdgeTX identity.
  - The `CFG` readback reports `src=RXnn`. The GUI must then show the candidate as **not effective (revoked: radio bind)**, never as active.
- **D3. A computer-initiated bind is needed for Milestone E.**
  - Under c4 a USB-applied candidate never runs the bind path (Concept D §1.3).
  - e1 adds a **bounded, computer-initiated bind** of the staged candidate. It is distinguishable from a radio bind: the restart is raised by control.
  - It goes through the same commit point, with ownership and revocation rules (contract e1 draft 2).
- **D4. Single instrument.** No workflow, readiness check or acceptance gate may require a second instrument (`SINGLE_INSTRUMENT_ARCHITECTURE.md`).
- **D5. Simulation is labelled.** Backend responses carry `mode` and `hardware: false` until hardware acceptance.

> **Sections 4 to 8 are no longer maintained here.** Assignments, order of work, gates and next actions are kept by the project coordinator outside this repository. Sections 1 to 3 (branches, images, interfaces, decisions D1–D5) remain the developers' technical reference; the text below is kept as history.

## 4. Dependency graph and critical path

```
c4 r2 (USBCTL3) ──review──► verdict ──┐
                                       ├──► e1 rebased on the accepted c4 ──► e1 independent verification ──► single-module bench plan ──► operator-authorized bench session
Milestone E e1 (isolated) ─────────────┘          ▲
   │  contract/schemas (published)                 │
   └──► workbench backend (simulated) ──► Concept D functional frontend ──► integrated app on the trunk
```

**Critical path:**
1. e1 firmware: candidates, CFG readback, digest, computer-initiated bind.
2. e1 tests: historical equivalence on the compiled image, the full USBCTL3 matrix on e1, adversarial cases.
3. Simulated workbench backend.
4. USBCTL3 verdict; e1 integrated onto the accepted c4.
5. Independent e1 verification.
6. Single-module bench plan, then operator authorization.

## 5. Acceptance gates (no self-certification)

| Gate | Owner | Pass condition |
|---|---|---|
| G-U3: USBCTL3 c4 r2 | USBCTL3 reviewer | ACCEPT on `USBCTL3_ACCEPTANCE_CHECKLIST.md` A–G |
| G-E-dev: e1 author verification | primary | `MILESTONE_E_TEST_REPORT.md`: equivalence, matrix, adversarial, resources, combined regression on the committed tree |
| G-E-ind: e1 independent verification | **alignment reviewer** (reassigned) | independent re-run plus their own derivation and negative controls; verdict file on their branch |
| G-GUI: functional frontend | Concept D session, verified by primary | works against `workbench/1` in emulated mode; no hardware claim; BR-1/3/7 kept |
| G-HW: bench session | operator | after G-U3, G-E-ind and G-GUI; `SINGLE_MODULE_BENCH_PLAN.md`; explicit authorization per step |

## 6. Integration order

1. Hosted phase 3 and Codex: done.
2. Single-instrument: done (`7f9302e`).
3. When G-U3 passes, or after corrections as c4 r3: e1 is rebased onto the accepted c4 through a documented merge, and the matrix and equivalence are re-run.
4. e1 merges into the trunk after G-E-dev. Firmware stays "development" until G-E-ind.
5. The Concept D frontend merges into the trunk after G-GUI, replacing the existing pages route by route, never as a parallel app.
6. One integrated bench candidate (image plus app), then the combined regression on the committed trunk.

## 7. Deferred (preserved; must not block Milestone E)

- two-receiver alignment (v2 not accepted);
- Sonoff integration;
- cross-instrument timing calibration;
- additional GUI concepts;
- upstream scheduler corrections (USA-A to USA-D);
- generalized protocol support;
- roadmap timing parameters (`op_*`);
- a single-flash receive-only plus transmit image. **This is an explicit future requirement**: today receive-only observation of a stock transmitter needs the `hdng-rx` image.

## 8. Next actions by session

| Session | Next action |
|---|---|
| **Primary** | implement e1 (candidates, CFG, digest, bounded computer bind) in `fw/control5-src`; equivalence and matrix tests; simulated workbench backend; publish contract draft 2; then the test report and the bench plan |
| **USBCTL3 reviewer** | complete the c4 r2 verdict. Also note author-reported reviewer-side issues: A2 expects `PONG`; A6 uses fixed r1 addresses |
| **Concept D** | adopt `rc-lab-candidate/1` names (§3 table); consume `workbench/1` in `emulated`/`fixture` mode once the backend lands on the Milestone E branch; implement D1, D2 and the transaction states; show the `op_*` fields as planned |
| **Alignment reviewer** | prepare independent Milestone E verification: an independent derivation reference (do not reuse `milestone-e/reference`), negative controls, and checks on `CFG` digests and on the computer-bind boundaries |
| Grok / Codex | none required; respond only to a concrete regression |
| Scheduler auditor | none required; findings stay on their branch, not sent upstream |
