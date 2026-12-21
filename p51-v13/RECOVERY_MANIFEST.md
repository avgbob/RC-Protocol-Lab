# Targeted P51 research recovery

Recovery branch parent: `4d425c54f04215a6719ed63cfe85a07e234e7ba5`. Historical commits were not rewritten. File hashes are in `recovered-independent-audit/SHA256SUMS.txt`.

| Material | Recovery source and status |
|---|---|
| `A1_RF_EQUIVALENCE.md`, packet replay, JSON, C++ writer replay and JSON | Recovered from untracked files in `/workspace/RC-Protocol-Lab/independent-audit` on checkout `research/independent-rf-hardware-audit`. Their prior author/commit provenance is **not established**. The A1 replay reads immutable Duet `dc56677c` event indexes and original `63c8ff0` fixture lines; both replay outputs matched the recovered JSON byte-for-byte. |
| `CONFIRMATION_TARGETED_AUDIT.md` | Same local untracked source; uploaded copy has identical SHA-256 `ec19b0d8…`. |
| `P51_CAUSAL_ISOLATION.md` | User-uploaded original document, SHA-256 `19968133…`; no Git commit containing this filename was found in available branch histories. It is preserved verbatim. |
| `DIAGNOSTIC_RESULTS.md`, `INVENTORY.md`, `STOCK_HANDSHAKE_AUDIT.md` | Same local untracked source; uploaded STOCK_HANDSHAKE copy has matching SHA-256 `eb582a93…`. These are reports, not substitutes for raw logs. |
| Earlier initialization and handover evidence | `63c8ff0` contains the checksummed P51 R1/R2 original recorder fixtures and `C1_P51_HANDOFF.md` / `P51_CAPTURE_DATAMINING_20261220.md`. Duet archive is committed on `research/duet-p51-forensics-20261220` at `dc56677c`. R2 causal report, raw `usb.raw` captures, scripts, tests and results are in the imported branch at `a7b276e` and `93cd36f`. Earlier independent architecture and radio-state documents remain in `p51-v13/independent-review/`. No raw capture was duplicated here. |
| Contributor diagnostic logs and firmware provenance | `a7b276e` preserves R2 raw USB records and `EVIDENCE_SHA256SUMS`. `897aca5` preserves R2 binary, build provenance and fidelity audit. The earlier diagnostic export is also available as `P51-Diagnostic-Export-20261221_093358.zip` in the session attachments. |

## Bundle and history check

The supplied `p51-r2.bundle` provided base `897aca52b43be92631e012cddb5b874a3266ee85`; `p51-r2-research (1).bundle` then verified against it and provided head `4d425c54f04215a6719ed63cfe85a07e234e7ba5`. Its four intervening commits are `a7b276e`, `93cd36f`, `d9721a7`, `4d425c5`, in that parent order. The earlier `p51-r2-research.bundle` ends at `93cd36f` and is not the latest revision. Remote `claude/p51-r2-a0-timer-research` also ends at `93cd36f`, so it omits the decision analyzer and firmware selection commits.

Search covered local and remote branch refs, bundle reachable commits, archive member names, available reflogs, unreachable-object scan, current paths and content terminology. No unreachable objects appeared. The three named reports are now recovered. Their historical authorship and original commit provenance remain uncertain where noted above; this does not remove the underlying original recorder fixtures or source commits needed for firmware selection. Treat conclusions in recovered reports as analyses and verify decisive claims against the cited primary records.
