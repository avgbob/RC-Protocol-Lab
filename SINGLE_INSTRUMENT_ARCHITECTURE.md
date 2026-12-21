# Single-instrument-first architecture (operator requirement, 2026-12-21 18:30)

**Requirement.** One compatible MultiProtocol module is sufficient to operate the core research platform. No user has to buy a second IRX4 Plus, a Sonoff or any other supplementary RF instrument. Supplementary instruments expand what can be **observed**; they never decide whether research can be done at all.

**Primary milestone.** One module. One firmware flash. One GUI. Multiple configurable identity candidates. Reproducible experiments. This is delivered by Milestone E (`MILESTONE_E_REQUIREMENTS.md`).

This document governs every roadmap, experiment definition, GUI view and acceptance criterion in the repository. Where an older document conflicts with it, this one wins. The conflicts found are listed in §6 and corrected there.

## 1. Principles

1. **One primary instrument is the standard configuration:** a compatible MultiProtocol module (IRX4 Plus class) over its USB port.
2. **Supplementary instruments are optional:** a second module, a Sonoff ZBDongle-P running mpm-v2, or other receivers.
3. **Capability discovery, not fixed assumptions.**
   - Connected instruments are identified: `host/irx4/identify.py`, `ports.py`, and the capability descriptors in `host/instruments/caps3.py` (`hdng-instrument-caps/3`).
   - Workflows ask for capabilities ("receive XN297 on one channel", "transmit SGF22 F35", "an independent second receiver"), not for named devices.
4. **Progressive enhancement.** When a supplementary instrument is present, the steps that can use it are *offered*: independent on-air checks, simultaneous second channel, cross-instrument comparison.
5. **Graceful absence.**
   - A missing optional instrument is not an error, a warning, an incomplete setup or a readiness failure.
   - The GUI shows what is connected and what it can do. It names an optional instrument only where a step actually needs it, as "optional: needs …".
6. **Honesty about the limits of one instrument.** Where simultaneous independent RF observation is scientifically necessary, that specific step says so (§3). It does not become a requirement of unrelated workflows.
7. **No manufactured evidence.** Internal firmware instrumentation (the module's own logger) is labelled as such. It is never presented as independent RF observation, and nothing is presented as synchronised across instruments unless it was measured.

## 2. Core workflows with one module

| Workflow | Works with one module | How, today or in plan | Supplementary instrument adds |
|---|---|---|---|
| Runtime configuration | yes | USB control protocol 1 on the P51 image (USBCTL3 c4 r2, in independent review) | — |
| Arbitrary identity candidate testing | **planned: Milestone E** | today: 10 compiled presets RX00–RX09 only; Milestone E adds runtime identity candidates on the same image | — |
| RF parameter experimentation | **planned: Milestone E** | staged, validated, applied at a controlled restart, read back from the firmware | on-air confirmation of the transmitted parameters |
| Guided binding and control experiments | yes | the module transmits from the radio bay; the operator observes the aircraft; the module's logger records its own replies (A0, OP replies, telemetry) | independent capture of the same exchange |
| Diagnostic recording | yes | the P51 image's logger (own TX/RX events); `hdng-rx` for receive-only observation of a stock transmitter | a second channel at the same time |
| Candidate comparison | yes | sequential runs per candidate, randomised order, repetitions; the same instrument for every candidate keeps the comparison fair | — |
| Hypothesis evaluation | yes | software (`host/hypotheses`, `p51_decide.py`), instrument-agnostic | — |
| Evidence preservation | yes | immutable captures, hashes, configuration records; instrument identity recorded per capture | — |
| Analysis and reporting | yes | offline engines and reports, instrument-agnostic | cross-instrument comparisons where captures exist |

**One-flash gap.**
- Receive-only observation of a *stock* transmitter uses the separate `hdng-rx` image.
- Transmitting experiments use the P51 control image.
- On one module, switching roles today means reflashing.
- Milestone E keeps the experimentation workflow inside **one** image, the P51 control image, which also records its own diagnostics. Receive-only observation of a stock transmitter stays an `hdng-rx` workflow until a combined observe mode is designed and reviewed. That is listed in §7 and does not block Milestone E.

## 3. Where one instrument is honestly not enough

| Question | Why one radio cannot answer it | What one instrument still does | Supplementary instrument |
|---|---|---|---|
| What exactly went on air from the module's own transmitter (timing, content), independent of the module's own record | The nRF24 is half-duplex: a radio cannot receive its own transmission, so the module's log is self-report | Firmware evidence: compiled-code checks, logger records, readback of the effective configuration. Labelled "internal instrumentation" | a second receiver on the channel |
| Stock transmitter and aircraft on **different channels at the same instant** | one receiver listens on one channel at a time (the transition study's 75 % blindness) | repeated runs with channel rotation; coverage is reported, not assumed | a second receiver on another channel (study D) |
| "The instrument emits nothing" checked **on air** | a receiver cannot certify its own silence | static and compiled evidence that no transmit path is reachable, the host allowlist, `tx=never` identification. Labelled "not on-air verified" | an independent listener (an optional on-air check) |
| Two-receiver timing alignment | needs two receivers by definition | — | research (§4) |

None of these is a prerequisite for the workflows in §2.

## 4. Two-receiver alignment: reassessed

- **Status:** optional research capability, **off the critical path.**
  - The independent review (`independent-verification/TWO_RECEIVER_ALIGNMENT_REVIEW.md`, IV-F016, IV-F017) did not accept it.
  - The operator records that the alignment candidate failed independent acceptance.
- **Preserved unchanged:**
  - code: `host/capture_ng/experiment_live.py` (secondary port), `test_experiment_dual.py`;
  - the experiment definition's optional step D;
  - the IV review and its findings.
- **Not a prerequisite** for Milestone E, the hardware validation plan, the GUI milestones or any acceptance gate.
- **What remains for it, as research only:**
  - separate packet bytes from buffer tails (IV-F016);
  - ambiguity-aware anchors;
  - drift with uncertainty (IV-F017).
- **In the GUI, step D:**
  - appears only as "optional: needs a second receive-only instrument";
  - is never recommended by the adaptive decision (it was not before either; this is now tested);
  - carries its clock-alignment caveat only where step D is shown.
- **Cross-instrument calibration and automatic retuning** are optional capabilities of the same research track.

## 5. GUI requirements

1. **Discover** connected instruments and show their actual capabilities: the identification result, the firmware identity, the capability descriptor.
2. **Show optional equipment only when present** (hardware check), or as "optional: needs …" on the specific step.
3. **Readiness** (contributor checklist, experiment readiness, session completeness) is computed from the workflow's **required** capabilities only. A complete single-instrument experiment never appears incomplete.
4. **The Experiment Workbench** (Concept D session) consumes the capability schema (`FIRMWARE_CAPABILITY_SCHEMA.md`, Milestone E). It does not hard-code device names.

**Implemented now (with `hopdiag-ng/host/tests/test_single_instrument.py`):**
- **Hardware check:** "No Sonoff dongle candidate found" is gone. A Sonoff is reported only when present, as an optional supplementary instrument.
- **Guided experiment card:**
  - the second-instrument status appears only when a second port was requested;
  - the two-receiver clock caveat appears only with the optional study D;
  - steps that need two instruments are labelled optional and say why;
  - the second-port field says to leave it empty for the standard setup.
- **Engine status:** `secondary_requested` is reported, so the GUI does not guess.
- **Legacy contributor recorder page:** a system the MULTI module cannot decode is now explained as a capability of the optional Sonoff, not shown as an error.

The test also asserts that every required step of the guided experiment uses one instrument, and that the adaptive decision never steers a one-instrument user into a two-instrument step.

## 6. Documents corrected

| Document | Was | Now |
|---|---|---|
| `CURRENT_HANDOFF.md` | "Milestone 2: two-receiver alignment" second in the order of work | moved to an optional research track; Milestone E is next after USBCTL3 |
| `hopdiag-ng/docs/ROADMAP.md` §1.5 / M2 | "IRX4 emits nothing, checked on the Sonoff" as a receive check | the single-instrument evidence path is required; the on-air check on an independent listener is optional enhancement |
| `hopdiag-ng/docs/ROADMAP.md` M2, M5 | cross-check against the Sonoff; "IRX4 first, then the same engine on the Sonoff" | IRX4 alone exits the milestone; Sonoff runs are optional enhancements |
| `DEVELOPMENT_STATUS.md` next steps | "validate optional D on actual devices" | marked research-only, not on the critical path |
| GUI (§5) | missing optional equipment shown as findings or status | shown only when present or needed |

**Checked and already single-instrument:**
- `hopdiag-usb-audit/HARDWARE_VALIDATION_PLAN.md`: one module, one bench session.
- `FIRST_HARDWARE_TEST.md`.
- `p51-v13/independent-review/MINIMAL_BENCH_VALIDATION_PLAN.md`: Sonoff "optional".
- The experiment engine: the second port is optional end to end.
- The C1 contributor milestone: IRX4 "or the Sonoff".

## 7. Revised critical path

1. **USBCTL3 c4 r2:** independent review (in progress). Any findings are folded in before hardware.
2. **Milestone E:** runtime identity candidates and RF parameters on the same image, with readback, evidence association and a GUI backend interface. Single module.
3. **One single-module bench session** (`SINGLE_MODULE_BENCH_PLAN.md`, Milestone E). Only after the acceptance gates and explicit authorization.

**Optional tracks, never blocking 1–3:**
- two-receiver alignment research (§4);
- Sonoff / mpm-v2 cross-checks;
- a combined observe-mode image (receive-only observation without reflashing), which needs its own design and review.
