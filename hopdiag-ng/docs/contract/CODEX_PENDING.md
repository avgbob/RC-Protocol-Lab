# TX-side items waiting for Codex (recorded 19 Dec while Codex is parked)

Nothing on the RX side waits for these: each RX change is complete and tested on its own. These are the TX-side
follow-ups that RX changes make possible or necessary. All TX files (`host/tx/`, `schema/`, Codex's tests) are
unchanged by the RX side except where noted in `RX_TX_INTERFACE.md`.

| # | Item | Why | RX side already provides |
|---|---|---|---|
| 1 | Chained follow-up evidence: `protocol_spec.evidence_index()` should accept a result whose evidence comes from an ancestor of the parent | `test_tx_qa_contract.py` fails closed on chained ancestry "pending RX lineage contract" | `result.session.lineage` (root ... current session ids, `runner.lineage()`); re-analysis and chained follow-ups replay that lineage in order (DEF-03/04) |
| 2 | Accept engine output `hdng-passive/2` beside `/1` | the result gained additive keys (`contradictions`, `bind_transition`, follow-up records) and P0-1 evidence semantics; the RX side keeps `/1` until the bridge accepts both | unchanged `/1` |
| 3 | `frozen_observations()` hides the value of a finding without capture references | a follow-up in which every request was abstained has no capture, so its `followup_evidence` (with the abstention reasons) is hidden from the reassessment | `followup_evidence.value.abstained`, `.refused`, `.results`, `.earlier_followups` |
| 4 | Confirm the RX `bind_transition` finding as the source of the spec's `bind_transition` property | the RX side added it (additive) so the property has an observation | `bind_transition` from a guided re-bind capture (DERIVED) |
| 5 | `CHECK` observations now carry the init: `crc16_0x1021@0xFFFF` | the hypothesis layer needs polynomial and init (Grok M3); a TX consumer reading the raw string should split on `@` | `hyp.observation()` |
| 6 | DEF-23 decision recorded: flags and numbers are distinct in request comparison (`True != 1`) | Antigravity's check expects Python equality | one shared helper (`runner._same`, imported by `protocol_spec`) |
| 7 | Imported files that declare themselves simulated | Grok cfa5d7d flags emulated imports tagged RECORDED; the bridge accepts RECORDED only, which stays right for real files | (pending, RX: an import provenance declaration) |

Statistical / confidence model: owned by Grok's review, not by Codex or the RX side (see Grok `cfa5d7d`
`CONFIDENCE_MATH_REVIEW.md`). The RX side made only conservative interim changes (polynomial-only check match neutral;
interim period-corroboration rule) and records them in `docs/beta/DEFECT_REGISTER.md`.
