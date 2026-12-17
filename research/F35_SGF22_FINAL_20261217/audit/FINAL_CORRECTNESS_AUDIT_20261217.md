# Final correctness audit, F35/SGF22 bench investigation (2026-12-17)

I ran this audit after the physical investigation closed. It uses only preserved files: the raw tree in `raw/f35bridge_tree_20261217.tar.xz` and the tools in `analysis/`. To repeat it, run `analysis/reproduce_audit.sh WORKDIR`. Its outputs are in `audit/outputs/`.

All bench times below are US Eastern local time. Raw logs carry UTC timestamps, which are local time + 5 h.

## Summary

| # | Check | Result |
|---|---|---|
| 1 | Analyzer uses the row in force at session start; historical results unaffected | **Pass, with one documented label change** (see 1) |
| 2 | Identity bytes, CRC, frequencies, bind state and row overrides agree with declarations | **Pass**; every block of B, C1, C2, D and F (see 2) |
| 3 | Every F-experiment block valid | **Pass**: 12/12 sessions, 0 off-row replies |
| 4 | No silent exclusions | **Pass**, with exclusions listed (see 4) |
| 5 | Arithmetic reproducible | **Pass**: computed in code for 26 matrix entries; logged CRC = computed CRC wherever an F record exists |
| 6 | Hashes and refs correct | **Pass** (see 6) |
| 7 | Required preservations | All present (see 7) |
| 8 | B strict reading under AMENDMENT_2 | **Finding**: under the declared combination rule, B is acquisition-dependent. Its row-1 support rests on the run 3 declaration (see 8) |

## 1. Analyzer row-at-session-start fix

`f35sr_analyze.py` changed between host revision r2 (`hopdiag341/host_r2/`) and r3 (`hopdiag341/host_r3/`, commit `a7370aaa`). Only one line changed: an F record now updates the session's row only before the session's first W line.

I ran both revisions on every retain-one raw log.

| Log | Firmware | Trials | r2 vs r3 CSV | Notes |
|---|---|---|---|---|
| `hopdiag33/.../raw_20261217_123617.log` | 3.3 | 615 | identical | no F records (3.3 has none) |
| `hopdiag33/.../raw_20261217_123440.log` | 3.3 | 0 | identical (no retain-one sessions) | |
| `hopdiag34/.../raw_20261217_144341.log` | 3.4 | 307 | identical | no F records |
| `hopdiag341/host_r2/.../raw_20261217_160400.log` | 3.4.1 | 75 | **differs in 3 label columns only** | `tx_row`, `row_derived`, `row_override` |
| `hopdiag341/host_r3/.../raw_20261217_165010.log` | 3.4.1 | 0 | identical (no retain-one sessions) | |

What changed in the 3.4.1 log:
- **Session 10 (C2 selector, 08 01 91, 15 trials):** r2 labelled `tx_row` 1, taken from the D experiment's `ROW 1` F record logged after the session. r3 labels it 4, the row actually transmitted.
- **Session 9 (E2, 08 00 92):** `row_override` was 4 (from B's first `ROW 4`). It is now 255.
- No measurement column changed.

The preserved `results_341/C2_selector_trials.csv` already carries `tx_row` 4 and matches the r3 rerun exactly (15/15 rows). Results from 3.3 and 3.4 are unaffected.

## 2. Identity, CRC, frequencies, bind state, overrides

`analysis/reaudit_rows.py` is independent of the HOPDIAG host tools. For each START..STOP session it reads only the raw log and rebuilds:
- the F record in force at START;
- the transmitted channels, normal windows and replies (code `e`/`s`) per TX channel from the W lines.

It also checks:
- every firmware line's XOR checksum and sequence continuity;
- that the logged flight-address CRC equals CRC-8 (poly 0x07, init 0) of `55 id0 id1 id2`;
- that the F channel list equals the SGF22 table row;
- that every transmitted channel belongs to that row.

`analysis/reconcile_bindrows.py` then matches every pre- and post-throttle LIVE window of each `bindrows` result to its raw session, by the F tour logged at START.

| Log | Firmware lines | Bad checksum | Sequence gaps | Sessions |
|---|---|---|---|---|
| r2 (A, E1, E2, B×3, C1, C2, D) | 161,462 | 0 | 0 | 62 |
| r3 (F) | 48,070 | 0 | 0 | 12 |

| Experiment | Declared identity / rows | Raw identity, CRC (logged = computed) | Sessions | Host outcome | Outcome recomputed from raw | All checks |
|---|---|---|---|---|---|---|
| B run 1 | 08 02 92; 4,1,4,1 | 08 02 92, 3E | 8 | NEITHER | NEITHER | ok |
| B run 2 | 08 02 92; 1,4,1,4 | 08 02 92, 3E | 8 | ONLY row 1 | ONLY_ROW_1 | ok |
| B run 3 | 08 02 92; 4,1,4,1 | 08 02 92, 3E | 8 | ONLY row 1 | ONLY_ROW_1 | ok |
| C1 | 08 01 92; 4,0 | 08 01 92, 01 | 8 | ONLY row 0 | ONLY_ROW_0 | ok |
| C2 | 08 01 91; 3,4 | 08 01 91, 08 | 8 | ONLY row 4 | ONLY_ROW_4 | ok |
| D | 88 00 92; 1,2 | 88 00 92, 1F | 8 | ONLY row 1 | ONLY_ROW_1 | ok |
| F | 08 02 F7; 0,2,1 | 08 02 F7, 02 | 12 | ONLY_ROW_1 | ONLY_ROW_1 | ok |

"All checks" means every one of the following held for every block:
- identity and transmitted row agree with the request;
- the logged CRC equals the computed CRC;
- the host's reply count is at most the raw session count (the host counts an armed sub-window only);
- responding/silent class agrees between host and raw;
- there are zero replies off the transmitted row.

Every block of every row test was flagged valid by the host.

**Bind state.** Every row test bound the identity under test (B records):

| Run | ACK cycles |
|---|---|
| B run 1 | 7 (after a first ACK of 215, treated as stale) |
| B run 2 | 49 |
| B run 3 | 37 |
| C1 | 11 |
| C2 | 6805 and 205 in the aborted attempt, then 61 |
| D | 59, then 37 after the power cycle |
| F | 55, then 37 after the power cycle |

**Row overrides.** The F record shows the requested `ROW` override and transmitted row for every session. The firmware-derived row (old 2-byte rule) is logged alongside:

| Identity | Derived row (old 2-byte rule) |
|---|---|
| 08 02 92 | 4 |
| 08 01 92 | 4 |
| 08 01 91 | 3 |
| 88 00 92 | 1 |
| 08 02 F7 | 0 |

**One stale F record.** In F, the F record logged at `ROW 0` (16:50:27) still shows the previous identity 88 00 92. `IDENT3` stages the identity, and it is applied at the next BIND. Every later F record, including all 12 session-start records, shows 08 02 F7.

**C2 selector session.** In session 53 of `R2_sessions.csv` (C2's retain-one session), the host sent `ROW A` after the firmware reported DONE (16:39:22, 15/15 trials complete). The module then hopped on row 3 until STOP. All 15 trials ran on row 4. The post-DONE W lines (2,243) are excluded from the raw counts and flagged in the CSV (`F_changed_in_session_at`).

## 3. F-experiment block validity

All 12 sessions (6 blocks × pre/post) were valid:
- **Row 0 and row 2:** 0 replies in all 8 sessions.
- **Row 1:** 315/527 and 311/535 replies (raw, pre/post throttle step), all on channel 30.
- **Off-row replies:** 0.
- **TX timeouts:** 0.
- **Host link:** 10,516 lines, 0 bad checksums, 0 sequence gaps.

## 4. Exclusions (none silent)

| What | Where documented |
|---|---|
| EXP4 (3.4) frozen-gap trials: 72/72 invalid (firmware reason 2, TX-complete timeout on the first post-gap packet). Reproduced from the raw v34 log (`audit/outputs/gapscan_v34.csv`: 8 sessions × 9 frozen trials, all reason 2) | `records/results_exp4/EXP4_FROZEN_GAP_AUDIT_AND_TIMING_20261217.md` |
| 3.3 64 ms blackouts on 97: 15/15 with uncounted TX timeouts; interpretation withdrawn | earlier evidence matrix `EVIDENCE_MATRIX_20261217_v34_r2.md` row 8a (in the raw archive, `results_exp4/`) |
| C2 attempt 0: aborted by a stray Enter before the operator confirmed, no data | `records/results_341/C2_attempt0_aborted.json` |
| C2 post-DONE row-3 tours: not counted (see 2) | `audit/outputs/R2_sessions.csv` |
| E2: 27 valid trials, 0 excluded | `records/results_341/E2_analysis.txt`; rerun identical |
| Operator-touch trials in B1/97 confirmations: reported both with and without | `records/results_B1/`, `records/results_97_confirm/` |

## 5. Arithmetic

`analysis/build_evidence_matrix.py` computes the following from the bytes for every entry:
- full-width sum and 8-bit sum;
- the row under three rules: 8-bit three-byte, 8-bit `id0+id2`, full width;
- selector and predicted traversal;
- flight-address CRC.

Wherever a raw F record exists, the computed CRC equals the logged CRC (B, C1, C2, D, F). It also equals the stock values 08 00 92 → 14 and 08 00 B1 → FD.

The observed row equals `uint8(id0+id1+id2) % 5` in all 21 identity entries with an observed or transmitted-with-telemetry row. In the 5 discriminating tests (B, C1, C2, D, F), no other candidate rule fits all five.

## 6. Hashes and references

- **Raw tree.** All 816 files present on the PC at inventory, plus 17 earlier transient snapshots, verify against `raw/ORIGINAL_FILES_MANIFEST.tsv` after extraction from the tarball.
- **Earlier r2 log snapshot.** The 16:42 analysis snapshot (sha256 `4d7d66b0…`, 24,084,469 bytes; `results_341/RAW_LOG_SHA256.txt`) is a byte-exact prefix of the final r2 log (28,733,630 bytes, sha256 `88725d3f…`).
- **Binaries.** The tested binaries' SHA-256 equal the copies on the bench PC (`hopdiag3x/` folders) and the hashes declared in the preregistrations (`b543dba4…` for `HOPDIAG341_USB.bin`).
- **Rebuild from the bundle** (performed on the full-history bundle of the working repository; the public copy carries the equivalent diag-branch bundle on top of V11). `HOPDIAG341_USB.bin`, rebuilt from the full-history bundle (branch `diag/f35-hopdiag341-20261217` @ `0acc1a85`) with `firmware/build/`, reproduced `b543dba4876fd94242b6e352382b05190e8aac538d8483d682d399a6b4441a19` exactly.
- **Bundle recovery** (working repository). The full-history bundle reassembled from its two parts matches its SHA-256. It clones into an empty repository with V11 `7c1116f9` and all six diag heads. The incremental bundle verifies against a repository holding only V11.
- **Re-analyses:**
  - C2 selector: with the preserved settings (20,000 permutations, fixed seed 99, declared cycle 24-71-55-39) the rerun reproduces exactly: best 24-39-55-71, corrected p 0.8079, declared descending cycle p 0.916. With the default 5,000 permutations the estimate is 0.814; the conclusion is the same. The asc-vs-desc comparison is identical.
  - E2: rerun gives tau 0.569, p 0.00025, Holm 0.0005; E2b p 1. Identical.
  - E1: the three L records are identical.

## 7. Required preservations

All of the following are present in the package:
- **B run 1:** NEITHER, with its uncertain cause. Possible operator timing: the first ACK came 3.4 s after BIND, before the YES prompt was answered.
- **C2:** the row result (row 4) together with its inconclusive selector result.
- **91 and 8F:** unresolved and partial.
- **Frozen-blackout tests:** the invalid earlier tests (EXP4, 3.3 64 ms) and the valid 3.4.1 results (E1, E2).
- **No detectable effect vs equivalence:** E2b, mode P and timing are all reported as "no detectable effect", never as equivalence.

## 8. Finding: B under the declared combination rule

`HOPDIAG341_AMENDMENT_2_20261217_1600.json` was declared before any 3.4.1 data. It says: "first unresolved, repeat ONLY_A or ONLY_B → ACQUISITION_DEPENDENT …, no arithmetic conclusion".

What happened:
- **Run 1 (16:18):** NEITHER.
- **Run 2:** the reversed repeat, ONLY row 1.
- Strictly, B was then acquisition-dependent.
- **Run 3 (16:26):** declared after runs 1–2 but before its own data, at the operator's request ("lets try again"). It re-ran the original order with the power cycle after the prompt. It gave ONLY row 1.

The run 3 declaration attributes run 1 to operator timing and reads B as supporting the three-byte row. This is a third run added after an unfavourable first run, so B's support is **conditional**. The final report gives B no more weight than that. The middle-byte conclusion does not depend on B: C1, C2 and F each discriminate the middle byte on their own, and each gave a single-run, unambiguous outcome.

## Preservation issues found

- **Transient `running/` copies.** 17 `serial_raw.log` files in `running/` were staged in an earlier session; `running/` is now empty on the PC.
  - 12 are byte-exact prefixes of the complete logs now in `results/` (verified).
  - 5 (C12-C2-after, C14-revert-rxnum-rebind, C15-rebind-monitor, C3-A2-cover-repeat, C4-passive-watch-61) exist only as these partial snapshots. Their complete versions are not on the PC. These are older bench runs from 2026-12-14 (pre-HOPDIAG), not part of today's row or recovery evidence.
  - All are preserved and marked in the manifest.
- **r3 log still growing.** The bench agent was still running after the investigation closed. The r3 raw log gained 812 `read error ClearCommError` lines after the module was unplugged (firmware lines end 17:02:50). The preserved snapshot is 8,727,950 bytes. The PC copy will keep growing until the agent is stopped. Nothing before 17:02:50 is affected.
- **Derived folders excluded.** Earlier analyzer runs created 24 `*_analysis/` files in the staged copies. They are derived, not original, and are excluded from the raw archive (listed as EXCLUDED in the manifest).
- **Rolling feed.** `hdbridge/live.txt` is a rolling feed; the preserved copy is the last state.
- **Per-run `lines.txt` copies.** Per-run `lines.txt` files duplicate parts of the raw logs; both are kept.
- **3.3 id1 not logged.** 3.3 B records do not log id1. It is 00 by the 3.3 identity table (`F35_hopdiag_core.h` line 69 at `5e3673f4`).
