# Upstream history search log (2026-12-17)

Repository investigated: https://github.com/pascallanger/DIY-Multiprotocol-TX-Module
Upstream master HEAD at time of search: `85810ab2a5cf90950368b2d89505864676cbc62d` (2026-12-16 14:41 +0100, "Add FX8820 SU-35 sub-protocol", #1232).
Local full clone (non-shallow): `/workspace/mpm-research/upstream` (box), with every PR head fetched as `refs/remotes/pr/*`.

## 1. Coverage achieved

| Source | Method | Coverage | Result |
|---|---|---|---|
| Git history | full clone + `git fetch '+refs/pull/*/head:refs/remotes/pr/*'` | 3,548 commits across all refs (2,692 on master), 11 upstream branches, 70 tags, 319 PR head refs | complete for what GitHub exposes publicly |
| Protocol source files | `scripts/census_scan.py` over every `Multiprotocol/*.ino` at master + every `.ino` ever deleted (`--diff-filter=D`) + rename detection (`-M --diff-filter=R`) | 125 current + 14 deleted files, 29 renames | `data/census_raw.json`, `UPSTREAM_PROTOCOL_CENSUS.csv` |
| SGF22 history | `git log --all -- Multiprotocol/SGF22_nrf24l01.ino` (33 commits incl. PR #1231) + pickaxe `-S'Original dump'`, `-S'0x0C, 0x2A, 0x1B, 0x39'`, `-S'0xFF - rx_tx_addr[3]'`, `-S'x3b\\x4b'` | every commit 31a9f686 (2024-02-15) .. 3a47599e/7c1116f9 (PR #1231) | hop table order provenance reconstructed (see findings) |
| Pre-SGF22 history | contributor prototypes in #944 (REALACC_nrf24l01.ino x2, SGF22_nrf24l01.ino x3), PR #1122 CX10_nrf24l01 prototype (5289eff6, 397627a3) | all attachments recovered | origin of fixed order documented |
| XN297Dump history | `git log -- Multiprotocol/XN297Dump_nrf24l01.ino` (41 commits, 6748f6ce 2019-05-08 .. 91199e14 2026-10-25); phase-3 code read at HEAD | complete | min-sample summary + packet_count carry-over artifact identified |
| Commit messages | `git log --all -i --grep` for hop (37 hits), channel order (17), sequence (8), scrambl (13), revers (31), sort (1), fixed channel (0), AUTO (36), modulo (0), resync (1), timing (21), frequenc (30), channel scan (0), XN297Dump (25) | all refs | relevant hits listed in ALL_RELEVANT_UPSTREAM_REFERENCES.csv; none mentions an identity-dependent traversal |
| Issues + PRs | `gh api --paginate repos/.../issues?state=all` | 1,053 items returned (739 issues, 314 PRs), numbers 1..1232 | 179 numbers not returned (deleted, transferred, or converted to discussions) |
| Issue/PR conversation comments | `gh api --paginate repos/.../issues/comments` | 7,515 comments | full text searched locally |
| PR review comments | `gh api --paginate repos/.../pulls/comments` | 16 comments | searched |
| GitHub Discussions | GraphQL `repository.discussions` (50 comments x 30 replies per discussion) | 141 discussions | #1064 (FLYBear FX922 binds as SGF22/F22) and #1184 (T28 servo stall, redirected to #655) relevant; no captures |
| Attachments | every `/files/<id>/`, `user-attachments/files`, paste/gist link with a text/zip/code extension in the corpus | 381 unique URLs, 381 HTTP 200 (curl), 611 MB | `provenance/attachment_fetch_log_381.json` (URL, issue, SHA-256, size) |
| Inline dumps in comments | regex for "Time between CH" / "RF channels identified" / "RX on channel" | 52 sources with dump content; 21 inline comment bodies with phase-3 timing extracted to files | parsed with `scripts/xn297dump_order_parser.py` |
| Corpus snapshot | issues + comments + review comments | 8,584 documents | `provenance/github_issue_pr_comment_corpus_snapshot_20261217.json.gz` |

Search terms applied to the full local corpus (case-insensitive): hopping, hop order, scrambled, order, sequence, reversed, sorted, fixed channel, AUTO, ID, modulo, %5, %4, &3, &0x03, resync, sync, timing, frequency table, channel scan, Time between CH, Channel order, C7 95 3C BB A5 (and reversed byte order / C-array forms), 27 51, 2B 0C, 50 E1, 0x3b 0x4b, SG F22, SGF22, F22S, J20, T28, FX922, Park10/ParkTen, KF700, SAYZON, REALACC, PAN2025, CX-10 red, sum, parity. Product/brand terms were used only to locate threads; family assignment was made from code and packet characteristics.

## 2. Primary captures found (all listed with hashes in RAW_CAPTURE_SHA256SUMS.txt)

In-family stock transmitter phase-3 (order) data: SG F22 1F 61 (#1097), KF700 J20 00 0B low-voltage session (#1097, order block not previously used), FMS T28 0D B6 Dump5 + Dump3 (#655), Cheerson CX-10 red 4C D7 (#542 paste), SG F22 2A DE (#944, order step failed), SAYZON F35 TX1 and TX2 (PR #1231 attachments; TX2 file SHA-256 `4f911532...` is byte-identical to the raw TX2 AUTO file the previous investigation listed as missing).

Out-of-family stock XN297 phase-3 data (used only for the non-universality question): WPL D12/KEI two identities (#1120, five inline dumps), YuXiang E190 (#1057), FX/SU35 QF009 (#1103), FX/BM26 (#1149, 3 channels), XK A280 (#1062, 5 channels), FX9630 "J20" (#801, FX family).

Previously unrecovered contributor code now recovered: #944 attachments 14275169 (REALACC prototype), 14305362, 14324125 (5-row table); also #1004 16822765/16826655 (F22S) and #1018 17123674 (J20).

## 3. Retrieval failures and unresolved references

| Reference | Status |
|---|---|
| RCGroups DIY Multiprotocol thread 2165676 p.1657, post 52092565 (rdba2k "note.txt", SG F22 TX photos; probably also the TX2 27 51 / TX3 2B 0C reports behind commit comments f1171051/4f17f76b) | Fetch tool got HTTP 402; curl got HTTP 202 with a proof-of-work challenge page; Wayback request returned no response. NOT inspected. NEEDS_BROWSER. |
| Raw dump behind CX-10 TX B (50 E1) array in PR #1122 | Never published; only the array in commit 5289eff6. |
| Raw evidence for SG F22 TX2 (27 51) and TX3 (2B 0C) | Only code comments located on GitHub. |
| 179 issue numbers not returned by the API | Not inspected (deleted/transferred/converted). |
| PR review bodies (as opposed to review line comments) and reactions | Not fetched. |
| Images (PCB photos, screenshots) | Not OCR'd; not used as evidence. |
| Zip attachments outside the family threads | Downloaded and hashed, not unpacked/searched (contents are logic-analyser exports for unrelated protocols). |
| Contributor forks other than PR heads | Not enumerated (GitHub lists >1,000 forks); only PR head branches inspected. |
| DeviationTX forum/wiki | Not searched beyond what upstream links (no SGF22-family protocol exists in Deviation). |

Exhaustiveness: the GitHub-hosted upstream material is covered essentially completely (git, issues, PRs, comments, discussions, attachments). Off-GitHub material (RCGroups, paste sites not linked from GitHub, private dumps) is not, so the investigation cannot claim exhaustive coverage of all community evidence.

## 4. Stopping rule

Searches were run once per term over the full corpus; no term was re-run or narrowed after seeing results to find agreeing examples. Every in-family chronological observation found is reported, including the partial T28 Dump3 constraint and the unresolved/secondary rows.
