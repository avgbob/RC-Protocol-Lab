# HOPDIAG-NG defect register

Sources: Antigravity independent QA (`antigravity/hopdiag-qa` @ `f92af56`, report `qa/qa_defect_report.md`, suite
`host/tests/test_qa_acceptance.py`, baseline `ab02b47`); Grok roadmap delta audit (`8ddbc95`). The independent suite is
merged unchanged and is never edited to pass.

States: **fixed** (code changed, own regression passes) · **verified** (the independent check passes at the current
head) · **open** · **deferred** (owner decision or later milestone) · **env** (depends on the test environment).

Independent QA suite at the current RX head: **34 of 38 pass** (was 12 of 38 at `ab02b47`, 17 of 38 after the
integration merges). Of the 4 remaining failures, 3 are checks that inspect source text or re-implement the old expression instead of
calling the code (the defects are fixed and verified behaviourally, rows marked ¹), and 1 is a deliberate design
decision that differs from the check's oracle (DEF-23).

| ID | Finding | Owner | State | Evidence |
|---|---|---|---|---|
| DEF-01 | `PAYLOAD_REPLAY.json` digests stale after an additive import finding | Codex | verified | Codex keeps the original frozen projection (`b41daf5`); `QA-REG-PAYLOAD-REPLAY-HASH` passes |
| DEF-02 | false names from a 16-bit sync tail and from a tool interval matching one of many cited periods | RX | fixed, verified | exact-length sync only; tool-interval period counts only with at most 2 cited periods, at least 3 observed channels and m·(n/84)^k ≤ 0.02 (interim rule pending Grok's statistical review and Codex's confidence model); `QA-HYP-SYNC-SUFFIX-MATCH` passes; corpus still 4 correct / 0 incorrect / 48 abstained |
| DEF-03 | re-analysing a follow-up session dropped its follow-up findings | RX | fixed, verified | re-analysis replays the whole lineage and re-executes recorded follow-ups; `QA-FU-REANALYSE-PRESERVES-FINDINGS` passes |
| DEF-04 | chained follow-ups re-acquired the grandparent's captures | RX | fixed | `lineage()` replays root -> ... -> parent in order; chain probe: 38 / 2 / 0 new captures (was 45 / 2 / 41); result carries `session.lineage`. Chained follow-ups stay allowed. TX evidence index for chains: Codex (its test fails closed until it reads `lineage`) |
| DEF-05 | `_summ` crash on partial RSSI; malformed-only capture counted as evidence | RX | fixed¹ | median over frames with RSSI; `evidence_obtained` only for valid frames / channels with energy / trace lines (`test_followup.py`) |
| DEF-06 | dispositions dropped RX abstentions | Codex | verified | `QA-REASSESS-KEEPS-ABSTENTIONS` passes |
| DEF-07 | same-second report name collision (assess, approve, identify) | RX | fixed, verified | `_unique_create` (name, name-2, ...); `QA-HTTP-TX-ASSESS-COLLISION` passes |
| DEF-08 | MPM-v2 port / transcript handle leak | RX | fixed¹ (`39f38ea`) | `test_runner_handles.py`: completion, exception, stop, failed identification, consecutive sessions |
| DEF-09 | `verify()` missed tampered results, stray captures, truncated index | RX | fixed, verified | sealed results, unindexed files, contiguous unique index ids; `QA-INT-DETECT-*` pass; `test_collections.py` checks tamper detection |
| DEF-10 | CRLF checkout breaks hash checks on Windows | RX | fixed (needs a Windows re-run) | `.gitattributes`: hash-checked and vendored trees `-text` |
| DEF-11 | launchers fall through to a second Python | RX | fixed, verified | one interpreter chosen by `where py` only |
| DEF-12 | GUI: abstentions not shown, review offered without a candidate, no disposition reasons | RX | fixed, verified | `QA-UI-*` pass; browser test covers the panel |
| DEF-13 | POSIX pty tests crash on Windows | RX | fixed (skip) | explicit `SKIPPED:` where `os.openpty` is missing; a Windows transport for the emulator is open |
| DEF-14 | failed zip import leaves read-only temp folders | RX | verified | `QA-INT-ZIP-CLEANUP-WINDOWS` passes at the current head |
| DEF-15 | emulated bench captures named as the physical ZBDongle-P | RX | fixed¹ | records name `MPM-v2 bench EMULATOR` (`test_runner_handles.py`) |
| DEF-16 | only the first contradicted property reported | Codex | verified | `QA-TX-MULTI-CONFLICT` passes |
| DEF-17 | `\r` inside a capture line changed the line count | RX | fixed, verified | lines read back split on `\n` only; a `\n` inside a line is refused at write |
| DEF-18 | tests crash or skip silently | RX + Codex | partly fixed | runner covers TX tests and `NOTRUN` with reasons; Codex guarded its tests; browser test extended; remaining: `#/hw`, zip import and resume in the browser test |
| DEF-19 | `/api/probe` without a port returned 200 | RX | fixed, verified | 400; the wizard's port test now also needs the typed approval used on the hardware page |
| DEF-20 | malformed PowerShell JSON unhandled | RX | fixed, verified | returns a parse error |
| DEF-21 | zero intervals counted | RX | fixed, verified | `dt > 0` only |
| DEF-22 | chance bound not clamped | RX | fixed, verified | `min(1.0, ...)` |
| DEF-23 | request comparison differed between RX and TX | RX + Codex | fixed (design differs from the check) | the defect was two different comparisons; now one helper: TX imports `runner._same` as `same_request`. Numbers compare by value (2 == 2.0) but a flag is not a number (True != 1), as Codex's `test_tx_qa_contract.py` requires. `QA-REPLAY-BOOL-INT-PARITY` takes Python `==` (True == 1) as its oracle and therefore still fails; decision for the operator / Antigravity: keep strict flags (recommended: a request with `fixed: true` is not one with `fixed: 1`) |
| DEF-24 | `json.load(open(...))` without close in the app | RX | fixed (TX report reader) | remaining sites to sweep |
| DEF-25 | git-coupled tests | Codex | verified | portable corpus sources (`2e03e38`) |
| DEF-26 | stale docs | RX | fixed | `STATUS.md` current section, `INSTALL_WINDOWS.md` (pyserial included), stale `derive.py` advice texts |
| DEF-27 | slow pure-Python fallback | RX | deferred | documented runtime; speed-up not scheduled |

¹ Independent check still reports FAIL because it inspects source text (`QA-PROV-MPMV2-HANDLE-CLOSE` looks for `_bench` in
the `finally` block; the release is in `_release()`, called from it), searches for the replaced line
(`QA-PROV-EMU-INST-NAME`), or evaluates the pre-fix formula itself on the new summary (`QA-FU-MALFORMED-NOT-EVIDENCE`).
The behaviour is verified by the RX tests named. Request to Antigravity: replace these three with behavioural checks.

Grok `8ddbc95`: P0-1 fixed (`ecc2d40`, Codex removed its exemption), P0-2 fixed (`39f38ea`), P1-2 and P1-3 fixed
(`a45ef7d`), P0-3 / P0-4 open (hardware, independent fixtures), P1-1 / P1-4 Codex.
