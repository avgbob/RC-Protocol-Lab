# INDEPENDENT_REVIEW_STATUS

**Branch:** `claude/independent-research-verification`, created from `ac04210`. No changes to other branches.

| Phase | State |
|---|---|
| A Recovery and baseline | Done: remote SHAs verified; images re-hashed from remote objects; rebuilt with the recipe directly |
| B USBCTL1 / TFIX1 adversarial audit | Done for this round: binary, call-graph, compiled-image lifecycle differential, alternative timer models. **3 confirmed correctness defects (IV-F001–F003) with a verified proposed patch** |
| C Historical evidence | HOPDIAG 3.3 events reanalysed (IV-F008): consistent with a lost revolution; random-stall alternative disfavoured, deterministic-stall alternative open |
| D P51 / SGF22 | Hypothesis matrix and parameter audit written; E-0 (offline H-T) is next |
| E Methodology | First-test review, timing budget, experiment designs E-0 to E-5 |
| F Continuous integration review | Takeover branch inspected only at its merge commit (757e9ca); full review pending |

**Unified Protocol Lab:** the GUI on the takeover branch does not use the USB control protocol yet (no references in `hopdiag-ng/gui` or `capture_ng`), so no GUI-vs-firmware state review is possible yet. The two-receiver alignment (4e11088) is pending review.

**E-0:** partly done (the successful run shows no wrap in its A1 phase). Blocked for the failing runs: the raw export is not in the repository (D-9).

**Not done:** full UPL host and GUI review; F-35 questions; SGF22 comparative work.

**Independence caveat:** see FINDINGS_REGISTER.md.
