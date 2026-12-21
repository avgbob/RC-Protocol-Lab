# 06 · Project dashboards and evidence

Screens:
- `*-project_P-ALIGN.png`;
- `*-evidence.png`;
- `*-evidence_F-3.png`;
- `*-analysis_A048.png`.

Prototype routes: `#/projects`, `#/project/<id>`, `#/evidence`, `#/evidence/<id>`, `#/analysis/<capture>`.

## 1. Project dashboard

One page answers "where is this investigation?":

| Section | Content |
|---|---|
| Header | Question; actions Capture, Experiments, Export |
| Finding counts | confirmed / conditional / refuted / unverified, as numbers |
| Findings | state chip, statement, level (MEASURED/DERIVED/INFERRED), "trace →" |
| Open questions | Q-n with the measurement that would answer it |
| Hypotheses | Research preset. The prototype carries them as UNVERIFIED findings (F-5); production gives them their own list |
| Equipment | devices from inventory with RF/instrument status |
| Captures | with integrity status (A048 shows *degraded (usbdrop 1170 B)*) |
| Firmware in use | by hash, with review status |
| Next step | one concrete action |
| History / notes | append-only timeline (production) |

The three prototype projects:

| Project | Source | Status |
|---|---|---|
| **P-ALIGN**, two-receiver timing alignment | the alignment takeover | `conditional` |
| **P-P51**, R2 A1-to-control transition | the P51 programme | `in progress` |
| **P-F35**, SGF22 hop and timing study | real F-35 profile facts plus SIMULATED captures, to show the layout | `simulated example` |

## 2. Finding states

| State | Rule | Display |
|---|---|---|
| CONFIRMED | Measured and reproduced from raw data | green chip |
| CONDITIONAL | Holds only under stated assumptions; the conditions are listed | amber chip; conditions in the trace |
| REFUTED | Shown false by a counterexample; **kept, never deleted** | struck-through chip; counterexample linked |
| UNVERIFIED | Proposed, not yet tested | neutral chip |

Example from real work: F-3 ("fingerprints unique within two captures establish shared transmissions") is REFUTED by the 60 ms probe and kept as the mandatory negative control.

## 3. Provenance trace

Every finding opens a trace (`.chain`) from the conclusion back to raw data:

```
Finding F-2 (CONDITIONAL, DERIVED)
  ← derivation: alignment engine hdng-alignment/2, parameters (timestamp error 100 µs, drift 200 ppm — declared, not measured)
  ← analysis: A048 summary
  ← capture: A048  sha256 dcf51036…  928 frames  degraded (usbdrop 1170 B)
  ← raw file: path in the data folder (read-only)
"What would change this": one receive-only two-receiver bind session on ch 28 (Q-1)
```

Rules:
- every link is clickable;
- hashes are shown at the provenance level;
- **raw data is always reachable**;
- the trace states which inputs are assumptions.

## 4. Comparison views (production)

- **Capture ↔ capture.** Aligned summary tables (frames, classes, intervals, integrity) with differences highlighted. This replaces the hidden S5 Compare.
- **Finding ↔ evidence.** For a conditional finding, list the evidence for and against side by side.
- **Firmware ↔ firmware.** Hash, size, review status, and the captures recorded with each image.

## 5. Evidence page

Four columns (one per state) across all projects, with filters by project, level and date. Refuted findings stay in the board, which is how a reviewer sees what was ruled out.
