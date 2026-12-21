# Reconciliation: recovered `codex/p51-v13-experiment` vs the takeover's `p51-v13/` material

The operator restored the branch on 2026-12-21 from a local Windows repository, without rewriting it. A verified bundle is kept at `C:\RC\P51-Recovery\p51-v13-experiment.bundle`. The takeover fetched it from `avgbob/RC-Protocol-Lab` and checked it independently, offline.

## 1. Branch identity

| Item | Verified |
|---|---|
| Head | `1b00123a05b2f8b2bf674413d2bd7084097f8420` (as stated by the operator) |
| `f766ad6eb8a75c749c28e7007c360c629a0ac937` | ancestor of head. Codex, 2026-12-20 08:06 −0500: "Add isolated P-51 V13 bind diagnostics and fixed-ID candidate" |
| `779115bf2e203bc194e4754a0ebf5569a870809e` | ancestor of head. Codex, 08:09: "Document P-51 identity priority and two-session bind audit" |
| `1b00123` | Codex, 08:25: "Package guided P-51 stock-handshake diagnostic kit" |
| Base | `eb88faa`, the head of `codex/hopdiag-tx`. The branch is exactly these 3 Codex commits on top of it. They add 32 files under `p51-v13/` only (4,465 lines) |
| Relation to takeover | **Not** an ancestor of the takeover, and neither is `eb88faa`. The later P51 line (`codex/p51-configurable-diagnostic`, stage 1 `6a11554`, 20 Dec 19:57) recovered its V13 source separately and does not descend from this branch |

## 2. Artifacts on the branch (hashed here from the git objects)

| File | Bytes | SHA-256 | Takeover status before recovery |
|---|---:|---|---|
| `p51-v13/dist/P51_V13_STOCK_ID_AETR.bin` | 59,948 | `5c2772aacfa46c056efb48ab847a1181cbd09258b63011028e1c60291a262547` | hash cited, artifact absent; **now recovered and matching** |
| `p51-v13/dist/P51_V13_GENERATED_AETR.bin` | 59,980 | `1b6247f33858792c5ce8dfe0d2b3aa6e3483d76671f2736548fdbf10869cf769` | prefix `1b6247f3…f769` cited in `recovered-independent-audit/INVENTORY.md`; matches |
| `p51-v13/dist/P51_V13_CONFIRM_LISTEN_AETR.bin` | 60,460 | `a3923151175a0ef88b49a191825baf5213284634a98d7063fe6774315afa0b04` | prefix `a3923151…0b04` cited; matches |
| `p51-v13/dist/P51_V13_STOCK_HANDSHAKE_AETR.bin` | 60,116 | `ea2547ea0f10b2e1b592fc462b6cb9f80f353adb0a2e0f5ae51d98d7e915efd9` | full hash cited in `STOCK_HANDSHAKE_AUDIT.md`; matches |
| `p51-v13/P51_V13_DIAGNOSTIC_KIT_20261220.zip` | 208,311 | `f54ea7c756e746672a08a40c8fd2fb682d4ce18fb35ca80ca3a94541f10bb372` | named in INVENTORY.md, which gave no hash ("from kit staging") |

Each image's manifest (`p51-v13/dist/*.json`) records `v13_commit 6a9cb5a7…`, `source_sha256 06c733b4…` and the bytes and SHA-256 above. They agree with the binaries.

## 3. Correction to an earlier finding: build source of the four V13 diagnostic images

`p51-v13/recovered-independent-audit/INVENTORY.md` (20 Dec) states: "None of the four diagnostic firmware variants has published build source." Its reason was that the manifests' `diagnostic_sha256` values (`f5547b77…` and `168059f3…`) matched no file on any branch. **That is superseded.**

`build.py` on the branch records `diagnostic_sha256 = sha256(p51-v13/SGF22_nrf24l01.ino)` as read from the builder's working tree. The builder was a Windows checkout with CRLF line endings, while git stores LF. Rehashing the committed file with CRLF line endings gives:

| Commit | SGF22 as stored (LF) | Same file with CRLF | Manifest value | Images |
|---|---|---|---|---|
| `f766ad6` (= `779115b`) | `4b32a512…` | **`f5547b771bc17f39…`** | `f5547b771bc17f390949…` | GENERATED, STOCK_ID, CONFIRM_LISTEN |
| `1b00123` | `e2e482d7…` | **`168059f34a703236…`** | `168059f34a703236194c…` | STOCK_HANDSHAKE |
| fork `0030585` (V13) `Multiprotocol/SGF22_nrf24l01.ino` | `5c5761ea…` | **`06c733b44d47b2b5…`** | `source_sha256 06c733b4…` | all four (base) |

So all four images have published source: the branch's `SGF22_nrf24l01.ino` at the commit shown, plus `build.py` with the per-variant defines (`P51_STOCK_ID`, `P51_STOCK_A0_CONTINUE`, …). Only the source hashes were compared. The images were **not** rebuilt, because the operator holds the originals and asked for no reconstruction.

## 4. File-by-file comparison with the takeover tree (`0e8f311`)

Of the 32 files the three commits add:

- **10 are byte-identical in the takeover:** `contributor-kit/Start-P51-Diagnostic.cmd` and the 9 files of vendored pyserial under `contributor-kit/vendor/`.
- **6 differ** because later Codex and Claude work rewrote them:
  - `.gitignore`, `README.md`;
  - `contributor-kit/README.txt`, `SHA256SUMS.txt`, `diagnostic.py`, `launcher.py`.

  The takeover versions are the later, configurable-diagnostic ones. The originals stay readable on the branch.
- **16 are only on the branch:**
  - the four images and their four JSON manifests;
  - the kit ZIP;
  - `SGF22_nrf24l01.ino` (the diagnostic V13 source);
  - `build.py`, `AUDIT.md`, `f35cal_core.py`, `make_contributor_kit.py`, `p51_v13_capture.py`;
  - `contributor-kit/test_simulated.py`.

## 5. Decision

- **No merge into the takeover.** That would bring all of `codex/hopdiag-tx` (`eb88faa`), which is not in the takeover's history, and the 6 overlapping files would have to be resolved against later rewrites. The master brief says not to merge blindly.
- **The branch is the preserved record.** Reference its artifacts by commit and path: `1b00123:p51-v13/dist/P51_V13_STOCK_ID_AETR.bin`. Nothing was copied, so no second, unverifiable copy of the binaries exists.
- `TAKEOVER_AUDIT.md` §2 and §6 are updated: the anchors are found, and the stock-ID image is available with a verified hash.
- The STOCK_ID image is the contributor recovery image named in `p51-v13/contributor-r2-run/CONTRIBUTOR_README.md`. It is not part of the Milestone D bench session, which runs aircraft-off and needs no recovery image.
