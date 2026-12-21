# Visual regression report

Generator: `python3 tools/ux/capture_screens.py OUTDIR`. It drives the real app in headless Chromium against a
temporary Collections root and simulated sources only.

| Set | Code | Images |
|---|---|---|
| `docs/ux/before/` | takeover `6b8398a` (design branch base) | 31 |
| `docs/ux/after/` | `design/unified-protocol-lab-ux` after merging takeover `b244232` | 35 (adds the stick prompt, focus mode and practice/component reference) |

Resolutions are 1366×768 and 1920×1080, in light and dark. The workflow test additionally checks for horizontal
overflow at 1280×720, 1366×768 and 1920×1080 on every route (no overflow found).

## Pairs to compare

| Screen | Before | After | Change |
|---|---|---|---|
| Operator prompt | `00-operator-prompt.png` | `00-operator-prompt.png`, `00-operator-prompt-stick.png` | Fixed action bar (answer · focus/pause · stop). Structured card: stage, headline ("THROTTLE HALF"), physical line ("Left stick — vertical axis — HALF" under Mode 2), animated Q X7 with the target and the caption "requested, not measured", the exact engine text below. |
| Focus mode | — | `00-focus-mode.png` | New. Large headline, phase strip, SIMULATED banner, 64 px controls, STOP on the right, elapsed time labelled "no target duration". |
| Home | `*-01-home.png` | same | App bar is one line at 1366 px; "Sessions RECEIVE-ONLY" scoped; no page-wide focus ring. |
| Collection | `*-02-collection.png` | same | Empty-controls note; new "Transmitter guidance" settings (profile, stick mode, channel order recorded as context only). |
| Guided experiment | `*-05-guided-experiment.png` | same | Simulator panel shows requested/effective as key-value pairs; JSON under technical details; protocol-1 confirmations from the takeover preserved. |
| P51 workflow | `*-06-p51-workflow.png` | same | Shared visual language and dark theme; state badges; operator steps numbered with ⚠ safety lines; EdgeTX RX number and Option as a settings table; disabled A0 control kept disabled; stop styling. |
| Results | `*-07-session-results.png` | same | Sticky section index; content unchanged. |
| Practice | — | `*-08-practice-and-components.png` | New component reference: every instruction kind and state. |

## Known visual limitations

* Button, trim and power placement on the Q X7 drawing is schematic. It is labelled as such, and instructions identify
  controls by name.
* The results page is still long. Only navigation was added; restructuring the findings is analysis-owned content.
* The contributor recorder (`recorder.html`) is unchanged and not in this report.
