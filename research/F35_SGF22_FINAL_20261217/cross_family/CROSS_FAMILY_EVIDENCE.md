# Cross-family evidence: reference to Grok's upstream census

**Source:** Grok's census, working-repository commit `2658208a43c9ade6544f681473116c510c2a702b`, revised in `8489e750a9fcf92989abde1233e319f640614613` (it qualifies the zero-sample `packet_count` corollary and removes workspace paths; classifications, defect mechanisms and the CX-10 correction are unchanged).

The `8489e750` version is included in this repository at [`research/UPSTREAM_MOD4_CENSUS/`](../../UPSTREAM_MOD4_CENSUS/):

| File | Content |
|---|---|
| `CONSOLIDATED_EVIDENCE_MATRIX.csv` | per-product chronology, prediction, quality, inference status |
| `FINAL_VERIFICATION_REPORT.md`, `final_verification/` | independent verification, 6-cycle tables |
| `VERIFIED_COUNTEREXAMPLES.md` | out-of-family cases |
| `NEWLY_RECOVERED_PRIMARY_CAPTURES/` | captures (third-party captures remain their authors'; see `NOTICE.md`); hashes in `RAW_CAPTURE_SHA256SUMS.txt` |
| `xn297dump_auto_audit/XN297DUMP_STANDALONE_DEFECT_REPORT.md` | the two XN297Dump defects |

## Classification

The orders below are frequency-rank cycles. For example, 1423 means lowest, highest, 2nd, 3rd. Selector predictions use the sum of the product's identity bytes, as Grok computed them.

| Product / identity | Order | Evidence class | Notes |
|---|---|---|---|
| SAYZON F35 TX1 08 00 92 | 1234 | **direct chronological stock observation** | all three non-reference channels timed; guided the mapping (consistent, not independent) |
| SAYZON F35 TX2 08 00 B1 | 1432 | **direct chronological stock observation** | as above |
| FMS T28 0D B6 (Dump5) | 1423 | **direct chronological stock observation** | all three timed, 12 samples each; retrospective |
| FMS T28 0D B6 (Dump3) | consistent | partial | adds no discrimination |
| KF700 J20 00 0B | 1423 | **equal-dwell reconstruction** | channel 61 untimed; 1234 and 1243 survive without the equal-slot assumption |
| SG F22 1F 61 | 1324 | **equal-dwell reconstruction** | channel 68 untimed; source of MultiProtocol's fixed SGF22 order, known before the mapping |
| SG F22 2A DE | 1324 | inference (prior work, not re-derived) | supporting only |
| Cheerson CX-10 4C D7 | 1423 | **corrected XN297Dump observation** | the printed summary (1342) is an artifact of XN297Dump Bug 1; CX-10 uses its own frequency sets, so the SGF22 row rule does not apply |
| CX-10 50 E1 | (1432 claimed) | not counted | no raw capture; same contributor's TX A array was defective |
| ParkTen F22S 29 B4 | unknown | **unresolved** | only ch45 membership observed; prospective target |
| SG F22 code-comment IDs 27 51, 2B 0C | unknown | **unresolved** | IDs only |
| WPL D12/KEI, YuXiang E190, FX/SU35 | 1243 / 1342; ascending | **out of family** | scope limit, not counterexamples; shows the mechanism is not universal among XN297 devices |

**What this adds.**
- Every in-family agreement in the census is **retrospective corroboration**: the captures were public, or the data was examined after the mapping was frozen. None is a prospective or blind test.
- The F35 bench tests (C1, C2, D, F and the declared selector tests) are the prospective evidence for the F35 receiver alone.
- No claim is made that the rule applies to every XN297 device, or to products outside the SGF22 five-row family.

## XN297Dump AUTO defects (independent contribution)

See Grok's `XN297DUMP_STANDALONE_DEFECT_REPORT.md` at the commit above.

| | Bug 1 | Bug 2 |
|---|---|---|
| Defect | the Phase-3 timeout path does not reset `packet_count` | the summary loop can leave out the entry in `time_rf[0]` |
| Introduced | `86778c59` | `190ebaef` |
| Effect | a bogus first sample can reorder the printed "Channel order" | index-0 omission |
| Proposed fix | reset `packet_count = 0` on that path | add `continue;` after `i=0;` |

Both defects are present in upstream master `85810ab2`. Upstream was not modified, and nothing was posted.

These defects matter for any traversal read from an XN297Dump "Channel order:" summary rather than from the raw "Time:" samples.
