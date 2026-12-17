# XN297Dump AUTO Phase-3 carry-over defect — corpus audit

Date: 2026-12-17. Scope: every raw XN297Dump AUTO capture in the existing local corpus. No new search, no upstream changes, no firmware.
Generator: `audit_xn297dump_auto_captures.py` (deterministic; rerun it to regenerate the CSV, JSON and inventory).
Upstream reference: `pascallanger/DIY-Multiprotocol-TX-Module` (master `85810ab2`, read-only).

This audit asks one question: **what did the Phase-3 `packet_count` carry-over defect do to historical captures?** It does not test the mod-4 hypothesis. Mod-4 appears only as one comparison column, and only for in-family (SGF22-lineage) IDs.

## 1. Coverage

| Item | Count |
|---|---|
| Unique AUTO captures (SHA-256) | 103 |
| Phase-3 sessions parsed | 114 |
| Duplicate sessions (identical fingerprint, provenance kept) | 4 |
| **Unique sessions audited** | **110** |
| In-family (SGF22 / CX-10 / T28 / J20 / F35 lineage) | 15 |
| Out-of-family | 95 |

Sources scanned (reproducible from the published repository plus documented upstream GitHub attachments, with no temporary workspace paths):
- Tracked repository captures under `research/**` (`SGF22_ANCESTRY` primary sources, `NEWLY_RECOVERED_PRIMARY_CAPTURES`, F35 extractions);
- Inline issue/PR/comment bodies from the tracked snapshot `research/UPSTREAM_MOD4_CENSUS/provenance/github_issue_pr_comment_corpus_snapshot_20261217.json.gz` (CR stripped);
- Documented upstream GitHub attachments passed via `--attachments-dir <dir>` (or `XN297_ATTACHMENTS_DIR`), including nested zips. Of the 103 unique captures, 37 are available directly in the published repository (24 tracked capture files + 13 inline bodies in the gzipped corpus snapshot), and 66 live only in external upstream GitHub attachments (31 distinct attachment files, every one indexed with its exact GitHub URL and SHA-256 in `corpus_inventory.csv` and `../provenance/attachment_fetch_log_381.json`).

To reproduce the full 103-capture run from any checkout:
```bash
python3 research/UPSTREAM_MOD4_CENSUS/xn297dump_auto_audit/audit_xn297dump_auto_captures.py --attachments-dir /path/to/downloaded_attachments
```
Running without `--attachments-dir` reproduces the 37-capture repo-only subset.

### Classification (unique sessions)

| Classification | All | In-family | Out-of-family |
|---|---|---|---|
| Unaffected | 18 | 6 | 12 |
| Suspected contamination | 12 | 1 | 11 |
| Strongly supported contamination | 10 | 0 | 10 |
| Corrected traversal | 6 | 1 | 5 |
| Insufficient evidence | 64 | 7 | 57 |

Why sessions were classed Insufficient evidence:

| Reason | Sessions |
|---|---|
| Only one Phase-3 block | 25 |
| Printed summary can't be reproduced (non-stock 1194 tool, garbled 902 labels, etc.) | 12 |
| No Phase-3 timing samples | 10 |
| Phase-2 period untrusted | 8 |
| Printed vs robust order conflict with no carry-over evidence, or degenerate/aliased phases | 5 |
| Other (index-0 omission only, many untimed channels) | 4 |

## 2. Defect mechanism (from XN297Dump_nrf24l01.ino, Phase 3, lines ~515-604)

**How a block runs.**
- Even `packet_count`: a compare-channel packet sets the time base, and the radio retunes to the target.
- Odd `packet_count`: the next received packet becomes a "Time:" sample.
- A block normally ends when `packet_count > LIM`, which resets it to 0.

**Limits by build.**
- LIM = 6 (3 samples) for 86778c59..02704205.
- LIM = 24 (12 samples) from 02704205 on.
- The limit is inferred per capture: a block with more than 3 samples means 24; otherwise the corpus date decides (before 2021-02-12 means 6).

**The defect.**
- The per-block timeout (`scan_counter > XN297DUMP_PERIOD_SLOW_SCAN`) moves to the next channel without resetting `packet_count`.
- After an early-terminated block, the next block can start with an odd count.
- Its first "sample" is then the time from block start to the first compare packet. That value has nothing to do with the channel phase.
- Because the printed `Channel order:` uses each block's **minimum** sample, one such sample can reorder the summary.

**Zero-sample block corollary (qualified).** A channel kept in Phase 2 that records zero samples in Phase 3 does **not** necessarily leave `packet_count` odd: if the block timed out after receiving a reference packet on the compare channel (`packet_count` incremented from even to odd) without receiving a target packet, it leaves an odd count; if it received no reference packet at all before timing out, it retains an even count (e.g., `0`). The carry-state simulator in `audit_xn297dump_auto_captures.py` (`carry_sim`) already models both outcomes (`{c0, c0+1}` for even `c0` with `k=0`). Thus a zero-sample block makes odd carry-in *possible*, not guaranteed. In the 610 ch44→45 (`b722d493#0` / `6cda07f1#0`) and FX620 Thr 24→50→54 (`352267ae#0`) cases, odd carry-in is inferred from the combination of the preceding zero-sample timeout *and* the strongly off-lattice first sample in the immediately following block (1216 µs vs. 11 clean samples at 13856 µs; 5471 µs vs. 7+ clean samples at 9406 µs).

**Second summary bug found during this audit (index-0 omission, 190ebaef+ builds), independently re-verified from source.**
- Introduced by `190ebaef` (2025-01-13), which changed the Phase-3 reference from `hopping_frequency[0]` to `hopping_frequency[compare_channel]` (the kept channel with the most Phase-2 packets, marked `*` on the "Keeping only" line) and started Phase 3 at `hopping_frequency_no=0`. The summary loop kept its old "reset `i=0`, then `i++`" restart. That restart was correct while index 0 was always the reference; it is wrong now that index 0 can hold a timed entry.
- Master `85810ab2` (`Multiprotocol/XN297Dump_nrf24l01.ino` lines 520-541; identical in `190ebaef` lines 520-541 and in every later revision of the file on any ref):
  - line 521 prints `hopping_frequency[compare_channel]` as `0us`;
  - line 522 sets `uint8_t i=0`;
  - line 529 inner search `for(uint8_t j=1;j<rf_ch_num;j++)` never examines `time_rf[0]`;
  - line 537 `i=0;` after printing, then line 539 `i++;`, so every later pass starts at `i=1`;
  - line 541 `while(i<rf_ch_num)`.
  So `time_rf[0]` is examined only on the very first pass (`i=0`, `next=i`).
- **Exact condition.** The entry stored in `time_rf[0]` is dropped from `Channel order:` if and only if `time_rf[0] != 0xFFFFFFFF` (index 0 recorded at least one sample) **and** `time_rf[0]` is strictly greater than the smallest stored minimum among the timed entries. If index 0 holds the smallest minimum (ties included), the first pass selects it and nothing is dropped. If index 0 recorded no samples it stays `0xFFFFFFFF` and is skipped, as intended.
  - `compare_channel != 0`: index 0 is a real target channel, so that **channel is missing** from the summary.
  - `compare_channel == 0`: index 0 is the reference's own self-block (`Time between CH:X and CH:X`), so the **repeated reference entry** is missing. This is a second manifestation that the audit did not flag, because `index0_omitted_from_summary` requires `not bd[0]['self_block']`.
- In every case the dropped entry is inserted nowhere else; the relative order of the printed entries is unchanged.
- Pre-190ebaef builds (reference `hopping_frequency[0]`, Phase 3 starts at `hopping_frequency_no=1`, loop `i=1`, inner `j=2`) do not have this bug.
- Index-0 target channel dropped (8 sessions, matching the audit flags):

| Session | Capture | Kept channels | Dropped channel | Printed | Summary with the entry restored |
|---|---|---|---|---|---|
| 71967e7f | QF009 SU35 (#1103) | 19 39* 59 79 | 19 (11479 µs) | 39-59-79-39 | 39-59-79-19-39 |
| cbe3b291 | Park10 (#1069) | 64 67* | 64 (330772 µs) | 67-67 | 67-67-64 |
| 0d10b119 | Park10 (#1069) | 64 67* | 64 (22150 µs) | 67-67 | 67-67-64 |
| 25df258c#0 | Park10 (#1069) | 66 67* | 66 (28022 µs) | 67-67 | 67-67-66 |
| 64f72017 | T28 Dump3 (#655) | 27 42* | 27 (36037 µs) | 42-42 | 42-42-27 |
| 025dea4e#3 | EAT15 (#1054) | 45 51* 52 58 59 67 | 45 (209452 µs) | 51-67-52-51-58-59 | 51-67-52-51-58-45-59 |
| 0bf45a20 | EAT15 (#1054) | 44 45* | 44 (7433 µs) | 45-45 | 45-45-44 |
| 1b1bffe6 | WPL (#1120) | 12 29 42 61* | 12 (19746 µs) | 61-29-42-61 | 61-29-12-42-61 |

- Reference self-block entry dropped (7 sessions, `compare_channel == 0`, not flagged in the CSV): 279d83a6 (BM26 #1149, 12:42356), 697d9250 (E190 #1057, 50:49734), 0176ca62 (WPL #1120, 12:39519), 7f6d5fd7 (A280 #1062, 65:15088), 7a165c1d (WPL #1120, 23:39471), 89d52849 (WPL #1120, 23:39534), fee3e088 (CX-10 #542, 55:4150). Only the duplicate reference entry is lost; no distinct hop channel is missing.
- Counter-example to "index 0 is always dropped": f7c82f38 (WPL #1120, kept 12 29* 42 61) has `compare_channel = 1`, but index-0 channel 12 has the smallest minimum (9674 µs) and is printed (`29-12-42-61-29`).
- Replay: `reproduce_190ebaef_summary_omission.py` translates the loop and reproduces the printed `Channel order:` in all 42 replayable post-190ebaef sessions (3 skipped: no kept channel). See `XN297DUMP_STANDALONE_DEFECT_REPORT.md`.
- Proposed minimal correction (not applied anywhere): add `continue;` after `i=0;` (line 537), so the next pass starts at index 0. Changing only the inner loop to `j=0` is **not** sufficient: in 2-channel sessions, and whenever no later index still holds an unprinted entry, the loop ends without examining index 0.

**Emulation check.** The exact version-specific summary loop was emulated. It reproduces the printed `Channel order:` for every stock-format session; the 12 mismatches are all non-stock or garbled output. "Defect-free emulated order" re-runs the same loop with the contaminated first samples removed.

## 3. Method (per capture, per block)

1. **Tokenize with raw 1-indexed line numbers.** Phase 2 gives the period P: either one packet per repeat, or a multi-packet dwell (gap plus intra-dwell intervals, giving intra offsets D). P counts as trusted when at least 60% of non-self samples are ≤1.1·P. Otherwise raw-value clustering is used.
2. **Simulate the set of possible carry-in states block by block.** This gives the expected full count, early termination (definite or possible) and whether an odd carry-in was possible.
3. **Test each sample against its block's modal cluster.** Residues mod P, allowing intra offsets. tol = max(250 µs, 1.5% P); block jitter is capped at 3·tol.
4. **Cross-session leave-one-block-out check.** Within the same issue (P within 3%, ≥3 shared channels), the expected phase of each block is solved from all other blocks with support ≥2, including the same session's other blocks. A cross-only deviation must exceed 3× the cross tolerance.
5. **Grade the evidence for each first sample.**
   - strong: odd carry possible, first sample off-lattice, the rest consistent, and capture background off-lattice rate ≤5% on stock output;
   - suspected: off-lattice and carry possible, but the capture is noisy or the evidence is weak;
   - unattributable: off-lattice with no possible odd carry.
6. **Robust order.** Sort the channels by robust phase relative to the reference. No mod-4 assumption is used. Unresolved channels are left out and listed.
7. **Classify each session.**
   - Corrected traversal: strong contamination that changes the order on shared channels, with no degenerate phase pair.
   - Strongly supported: strong contamination without an order change, or an order that can't be reconstructed.
   - Suspected: suspected evidence only.
   - Unaffected: every target consistent, background ≤5%, no conflict and no degenerate phases.
   - Insufficient evidence: everything else.

## 4. Corrected traversal (6)

| Session | Capture (raw line) | Anomalous sample | Mechanism | Printed | Robust | Upstream | Mod-4 |
|---|---|---|---|---|---|---|---|
| fee3e088 | research/SGF22_ANCESTRY/phase4/primary_sources/mp542_cx10/542_hexwell_GiornoMessed_AUTO_dump.txt (dup in NEWLY_RECOVERED…/in_family_stock/) — CX-10 4C D7 | 55→66 hdr L132, **L133 = 2636 µs** (dev 7412 µs; block min) | 55→60 (L122) timed out at 9/12 → carry 18/19 | 55-66-71-60 | **55-71-60-66** | SGF22_nrf24l01.ino:175-182 FORCE_SGF22_CX10_ORIGINAL_ID 4CD7 = 55,66,71,60 (**inherits printed defect**) | sel 3 → 55-71-60-66 |
| b722d493#0 | attachments/610_7049377_radio.and.plane.on.log (also 610_7049375_only.radio.on_2.log) — F949G | 45: **L225 = 1216 µs**; 65: **L250 = 13090 µs** (cross exp 20762) | zero-sample block 5→44 (L223) → odd carry possible (inferred from off-lattice L225); 5→55 (L237) timed out at 11/12 | 5-45-15-25-35-65-55-75 | 5-15-25-35-45-55-75 | MT99xx_ccnrf.ino:333-337,452-456,476-478 ascending | N/A (out of family) |
| b722d493#1 | same file, session 2 | 75: **L506 = 16821 µs** (cross exp 24219) | 5→65 (L496) timed out at 8/12 | 5-15-25-35-45-75-55-65 | 5-15-25-35-45-55-65-75 | ascending | N/A |
| a0f9e7bb | attachments/610_7049446_Turning.on.and.off.the.airplane.log | 65: **L207 = 13073 µs** (cross exp 20762) | 5→55 (L194) timed out at 11/12 | 5-15-25-35-65-45-55-75 | 5-15-25-35-45-55-75 | ascending | N/A |
| 64d1b0d7 | attachments/1048_18470265_H36.Dump.zip!H36 Dump/H36 normal mode.txt | 58: **L124 = 2183 µs** (dev 28659) | 43→54 (L116) timed out at 6/12 → carry 12/13 | 43-58-54 | 43-54-58 | H36_nrf24l01.ino:37-39,88-89 = 54,58,49,43 (consistent with robust; not inherited) | N/A |
| 352267ae | attachments/704_9075809_FX620.zip!Thr.log | 54: **L157 = 5471 µs** (cross exp 9385) | zero-sample block 24→50 (L155) → odd carry possible (inferred from off-lattice L157) | 24-34-54-44 | 24-34-44-54 | FX_nrf24l01.ino:88-91,342-353 base+10i = 24,34,44,54 (not inherited) | N/A |

Confidence: High for the 610 and FX620 sessions and for H36. Medium for a0f9e7bb (a single contaminated channel), and Medium for CX-10 because channel 66 rests on only two clean samples. Note also that 2636 µs isn't exactly reproduced by timing simulation (the closest simulated value was 3213 µs; see the earlier verification).

## 5. Strongly supported contamination (10): order unchanged or not reconstructable

| Session | Capture | Anomalous first sample(s) | Printed | Robust | Upstream |
|---|---|---|---|---|---|
| 4dace091 | attachments/704_9106558_20220714.Bind.Ghosting.zip!20220714 Bind Ghosting.log | 15: L183 = 8522 | 2-34-22-50-18-15-122 | 2-18-15-122-22-34-50 | (bind; ghost-laden) |
| 2737d42a#0 | …!20220714Bound.log | 34: L248 = 5715; 44: L286 = 2312 | 8-44-34-50-18-60-70-54-38-24-40 | 8-34-50-18-60-54-38-70-40 (44 unresolved) | 24-34-44-54 |
| 5fad1a35 | attachments/610_7062975_Only.bind_2.log | 52: L140 = 45170 | 2-12-…-72 | same | bind ascending |
| d02d9128 | attachments/610_7062958_Only.bind_1.log | 42: L133 = 15118; 72: L161 = 103336 | 2-12-…-72 | same | bind ascending |
| 279d83a6 | attachments/1149_25318069_BM26-1.txt | 48: L83 = 32799 | 12-48-67 | same | — |
| 56293d05 | attachments/801_10367910_J20.log | 24: L184 = 7070; 51: L219 = 15156; 60: L239 = 17379; 88: L247 = 19812 | 19-24-26-30-58-51-60-56-88-42-23-72 | degenerate (aliased) | FX9630 19,26,56 (taken from J20-2.log, which is Unaffected) |
| 617f1ac4 | attachments/704_9075212_FX620.2.zip!FX620 2.log | 24: L203 = 85988 | 8-28-44-38-54-24-40-18 | 8-28-44-38-54-24-40 | 24-34-44-54 |
| 697d9250 | inline_dumps/1057_body_pascallanger.txt (E190) | 53: L18 = 18947 | 50-53-66-73 | same | — |
| 7a165c1d | inline_dumps/1120_3115296657_Pencilvestr.txt (WPL) | 37: L79 = 18297; 70: L94 = 11424 | 23-37-70-54 | same | WPL 23,37,70,54 |
| 1b1bffe6 | inline_dumps/1120_3115301119_Pencilvestr.txt (WPL) | 29: L84 = 32321 (cross exp 9917; second sample 9868 is consistent) | 61-29-42 (12 dropped by index-0 bug) | 61-29-12-42 | WPL 12,42,61,29 (cyclic match) |

The FX620 20220714 captures (bind ghosting, Bound) contain many image or ghost channels. Their "traversal" is the dumper's channel list, not a TX hop sequence.

## 6. Suspected contamination (12): weak or noisy evidence

| Session | Capture | Flag (raw line) | Notes |
|---|---|---|---|
| 80ba6654 | 610_7049456_While.moving.throttle.log | 35: L152 = 23212; 55: L175 = 28908 | order already ascending |
| b92792cf | 610_7049471_While.moving.pitch.log | 35: L172 = 17508; 45: L176 = 28641 | printed 5-15-25-35-45-65-55-75 vs ascending: **possible** order change, noisy |
| 2f03d6e4 | 610_7049430_While.moving.aileron.log | 65: L198 = 14062 (cross 20760) | printed …45-65-55-75: possible order change, noisy (background >5%) |
| a36b1602 | 610_7049483_While.moving.everything.i.can.log | 55: L163 = 19656; 75: L176 = 60278 | printed ascending; robust 55/45 swap is unreliable |
| 22370009 | 610_7048655_only.radio.on.log | 65: L215 = 187741 | order ascending |
| 9a3a3fb4 | 1048_18468178_H36_dump.txt | 50: L257 = 2020; 58: L272 = 67672; … | 15-channel noisy capture |
| da9f0ca4 | 798_10334346_xn297-dump.zip!xn297-dump.log | several | unidentified, noisy |
| a8a7c9a0 | 902_13259649_rf.signal.dump.txt | 27: L473 = 149115 | garbled labels |
| 100d5269 | 704_9075211_FX620.1.zip!FX620 1.log | 70: L185 = 299979 (cross 9411) | ghost channel 70 |
| 11c1928f | 944_15003015_new.3.txt (SG F22 2ADE, in-family) | 52: L218 = 51629 | spurious reference 18; not mod-4 testable |
| 0176ca62 | inline_dumps/1120_3122177968_Pencilvestr.txt (WPL) | 61: L136 = 17823 (cross 19785; dev 1962 > tol 890 but < 3×) | single-sample block after 12→58 timeout |
| 7f6d5fd7 | inline_dumps/1062_body_pascallanger.txt (A280) | 69: L94 = 16722 | order 65-69-73-77 unchanged |

## 7. Unaffected (18)

**In-family:**
- F35 TX1 ad513d4f#1: 24-39-55-71.
- F35 TX2 4f911532: 12-57-42-27.
- T28 Dump5 9b81c7bc: 12-57-27-42.
- J20 de458293: 15-30-45 (partial).
- SG F22 1F61 ac20fe3b: 21-52-36 (partial).
- T28 Dump3 64f72017: index-0 omission of 27; robust 42-27.

**Out-of-family:**
- FX620: Ail, ail2, thr2, 1209e378, d3759347 (all 24-34-44-54).
- FX620 2737d42a#1.
- FX9630 J20-2 2f5c07a1: 19-26-56, the source of the upstream array.
- WPL 89d52849 (23-37-70-54) and f7c82f38 (29-12-42-61 = cyclic 12-42-61-29).
- 1194 two-channel sessions (570a266d, dc0ce155, 7d0ed5dc, 5e3da72e).
- ZC-Z50 56f37237#1.

## 8. Is CX-10 4C D7 isolated?

Every upstream implementation that has a dump-derived order was compared against the robust reconstruction:

| Upstream file | Lines | Order | Status |
|---|---|---|---|
| SGF22_nrf24l01.ino | 175-182 | 4CD7 = 55,66,71,60 | **Inherited the defective printed order** (fee3e088) |
| H36_nrf24l01.ino | 88-89 | 54,58,49,43 | Its dump capture's printed order was contaminated (43-58-54), but upstream agrees with the corrected order |
| FX_nrf24l01.ino (FX620) | 342-353 | base+10i | Its dump capture's printed order was contaminated (24-34-54-44), but upstream agrees with the corrected order |
| MT99xx_ccnrf.ino (F949G) | — | ascending | Its dump captures' printed orders were contaminated, but upstream agrees with the corrected order |
| FX_nrf24l01.ino (FX9630) | — | 19,26,56 | Taken from J20-2.log, which is clean, not from the contaminated J20.log |
| WPL_nrf24l01.ino | 84, 89 | — | Contamination present, but the printed order was unaffected |
| 1057 E190 / Yuxiang_nrf24l01.ino | — | — | Contamination present, but the printed order was unaffected |
| 1149 BM26 | — | — | Contamination present, but the printed order was unaffected |

**Answer: the CX-10 4C D7 FORCE array is the only verified affected upstream implementation identified in the audited corpus.** This is not a claim that no other upstream order was affected: 64 of the 110 audited sessions are classified Insufficient evidence, so their printed orders could not be checked against a robust reconstruction, and stock dumps that were never captured or archived are outside this audit. The second CX-10 array (50E1) has no raw AUTO capture in the corpus and remains unassessed. The defect is not isolated as an event: it shows up in at least 16 unique sessions (Corrected plus Strongly supported) across issues 542, 610, 704, 801, 1048, 1057, 1120 and 1149. Elsewhere it didn't propagate, because maintainers used tables, ascending traversal, other clean captures, or manual inspection.

The second CX-10 array (50E1 = 59,75,70,65) has no raw AUTO capture in the corpus, so it can't be assessed.

## 9. Reassessment of out-of-family, ambiguous and earlier-rejected captures

**WPL D12 KEI (#1120).** All four sessions were re-examined.
- The 23,37,70,54 (=1243 rank) and 12,42,61,29 (=1342) orders **survive correction**.
- The contamination found (7a165c1d, 1b1bffe6, 0176ca62) doesn't change either order.
- **These remain genuine counterexamples to any claim that mod-4 traversal is universal among XN297 devices.** Mod-4 isn't applied to them; they are out of family.

**FMS T28 Dump5 (9b81c7bc).**
- Clean, with printed = robust = 12-57-27-42.
- This **conflicts with the upstream SGF22 row order** (12,42,27,57).
- The pre-existing discrepancy is retained, not explained away.

**SG F22 2ADE (#944, 11c1928f).**
- The spurious reference channel 18 and a suspected first sample leave the in-family order untestable.
- Kept as Suspected / not mod-4 evidence.

**J20.log (801).**
- Heavily contaminated and phase-aliased, so no corrected order is claimed.
- J20-2.log is clean and supports upstream FX9630.

**Noisy / non-stock captures stay in Insufficient evidence or Suspected, not discarded.**
- 1194 tool variant;
- 902 garbled labels;
- 798 unidentified;
- H36_dump (15 channels);
- 610 "while moving" logs.

**F35 TX1/TX2 were inputs to deriving the mapping**, not independent tests. They are Unaffected by the defect.

## 10. Limitations and confidence

- **Heuristic estimates.** Period, mode and intra-offset estimation are heuristic. Tolerances (250 µs / 1.5% P, cap 3×) were fixed before classification but chosen by the auditor.
- **Short blocks.** One- and two-sample blocks depend on cross-session expectations from the same issue, and channels with no clean sample are left unresolved rather than guessed.
- **Aliasing.** Multi-packet dwell schemes can alias phases (801 J20.log, FX620 bind), and such sessions can't be called Corrected.
- **Inferred limits.** The packet limit is inferred, not read from the build.
- **Source fidelity.** Inline markdown dumps may have lost lines. The 1194 non-stock tool output isn't fully emulated.
- **Defect-free order.** The "defect-free emulated order" removes only first samples graded strong or suspected. Other noise isn't removed.
- **Confidence overall.**
  - High: the mechanism, and the sessions listed High.
  - Medium: CX-10 (66 has two clean samples; 2636 µs not exactly simulated).
  - Low: every Suspected row.
- **Neutrality.** No sample was discarded for contradicting mod-4. Mod-4 is reported for in-family sessions only, and out-of-family rows show "N/A (out of family)".

## 11. Files

All files are in `research/UPSTREAM_MOD4_CENSUS/xn297dump_auto_audit/`:

| File | Contents |
|---|---|
| XN297DUMP_AUTO_DEFECT_AUDIT.csv | one row per session, with line refs, calculations, 4-way comparison, classification and confidence |
| XN297DUMP_AUTO_DEFECT_AUDIT.md | this report |
| audit_xn297dump_auto_captures.py | generator |
| xn297dump_auto_audit_details.json | per-block samples, carry states, cross-session checks and evidence |
| corpus_inventory.csv | SHA-256 and every provenance path |

Original files are untouched.
| reproduce_190ebaef_summary_omission.py | independent replay of the 190ebaef summary loop, minimal reproduction and fix check (added in the follow-up verification) |
| XN297DUMP_STANDALONE_DEFECT_REPORT.md | standalone report on both XN297Dump AUTO bugs (added in the follow-up verification) |
