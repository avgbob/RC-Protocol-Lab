# Provenance manifest

## Origin of the data

| Item | Origin |
|---|---|
| Bench PC | Windows, user folder `Downloads\f35bridge\`, IRX4 Plus on COM4 (native USB), Q X7 radio |
| Collection | Staged from the PC through the Claude desktop file bridge on 2026-12-17, between 17:00 and 17:06 local (US Eastern). Staging copies bytes unchanged |
| Inventory | 816 files on the PC at inventory time. Paths, sizes and PC mtimes are in `raw/ORIGINAL_FILES_MANIFEST.tsv` |
| Earlier transient snapshots | 17 `running/*/serial_raw.log` copies staged in an earlier session. 12 are verified prefixes of complete logs; 5 are the only surviving copies of 2026-12-14 runs (see audit) |
| Excluded | 24 `*_analysis/*` files created by analyzer runs on the staged copies (derived, not original) |
| Archive | `raw/f35bridge_tree_20261217.tar.xz` (tar sorted by name, uid/gid 0, fixed mtime; real PC mtimes are recorded in the manifest). Public copy: the Windows user folder name is replaced by `<user>` in `bridge.log` and `AB_pack/README_AB_BRIDGE.md` |

## Time base

- Raw log lines carry the host's UTC receive time (local + 5 h).
- Commands sent by the host appear as `# <utc> > <seq> <command>` lines.
- Declarations state local times.

## Raw logs used by the findings

| Log (path inside the tree) | Firmware | Experiments | SHA-256 |
|---|---|---|---|
| `hopdiag32/agent3/lab/bench-1217-act/raw_20261217_113930.log` | 3.2 | 3.2 agent runs (pre-3.3) | `ead69105afc9332346822b53893251865d56a9a2eda5aa02fa48e0b049f7a414` |
| `hopdiag33/lab/bench-1217-v33/raw_20261217_123440.log` | 3.3 | 3.3 runs before the campaign log (no retain-one sessions) | `55e58a2b6a1232f5f0691688407b455b0debee6ffabde9ac0f27febaf51f3d56` |
| `hopdiag33/lab/bench-1217-v33/raw_20261217_123617.log` | 3.3 | B1, 92, 97, 8E, rows 1–3, OWN, 93 (retain-one) | `64d16c74985d448fb97f2bbc359d0830792f7c4790c9a2b940f7bbbe75c814c5` |
| `hopdiag34/lab/bench-1217-v34/raw_20261217_144341.log` | 3.4 | EXP1 09 00 91, EXP2 08 05 92, EXP3 8F/91, EXP4 08 00 92 | `cb702b59cf7ebfc3aecd4890c3e450faab1f72bba04c0a866320eaebb68d61b7` |
| `hopdiag341/host_r2/lab/bench-1217-v341/raw_20261217_160400.log` | 3.4.1 | A, E1, E2, B×3, C1, C2, D | `88725d3f4f56903d7e92b76d244c742f1c4bee5b6c357718881ee147c9ea994b` (16:42 snapshot `4d7d66b0…` is a byte-exact prefix) |
| `hopdiag341/host_r3/lab/bench-1217-v341/raw_20261217_165010.log` | 3.4.1 | F | `e67b0b9c129ceaefc6b0577dd90a96f79403671c61b63399e0aee580ef922931` (8,727,950 bytes; firmware lines end 17:02:50 local, then host read errors) |

Earlier 3.1 logs (`hopdiag31/logs/`), the Dec 14–15 `results/` runs and the A/B packs are also in the tree.

## Firmware

**Repository.** `avgbob/DIY-Multiprotocol-TX-Module` (fork of `pascallanger/DIY-Multiprotocol-TX-Module`).
- Base V11: `7c1116f9496b3a83a8c61e90e96d82eb38143a68` (2026-12-14, "SGF22: document F35 sub protocol").
- V12 `a7cf84182890d2605b30caa3f509a3300739ffd2` and PR #1231 were not used and not modified.

| Diag branch (not pushed anywhere by this work) | Head | Head time |
|---|---|---|
| `diag/f35-hopdiag-20261217` (HOPDIAG3) | `f466da7013a954fe5439ff35011a9827c8cb4844` | 2026-12-17 09:47 |
| `diag/f35-hopdiag31-20261217` | `d99c892a2154e971a33b2627fd78682b146d12aa` | 10:19 |
| `diag/f35-hopdiag32-20261217` | `f1d814e0713fa0680a565c93aa4b67617ef81e1e` | 11:38 |
| `diag/f35-hopdiag33-20261217` | `5e3673f4217955b8d8797951238e1f1fbff80e58` | 14:15 |
| `diag/f35-hopdiag34-20261217` | `d1f4663c4b03851dcba8bdd7d89d48e75d55fe00` | 15:29 |
| `diag/f35-hopdiag341-20261217` | `0acc1a852289db5c47c63952cc3df4c0713c5de3` | 16:48 |

- All six heads are in `firmware/hopdiag_diag_branches_incremental_from_V11.bundle` (base: V11 in the public fork). The commits were re-issued with the no-reply author address on 2026-12-17; IDs in this file are the original ones, see `firmware/COMMIT_ID_MAP.tsv`.
- The history is linear (each head is an ancestor of the next).
- `Multiprotocol/` is unchanged within each version after its firmware commit. For example, 3.4.1 firmware commit `13a04269` is identical to head `0acc1a85` in `Multiprotocol/`. So each head builds the tested binary.

| Tested binary | SHA-256 | Used for |
|---|---|---|
| `HOPDIAG31_USB.bin` | `7ab9c769cbe607eb674f6406c86fd68b7ecee3785932e30a8e6c68e39679309e` | 3.1 activation |
| `HOPDIAG32_USB.bin` | `752c1226ac442d65c49769066f5d2e723d00f86038e7a0f8d50d0de4c99695d5` | 3.2 runs |
| `HOPDIAG33_USB.bin` | `db8c08b5d2130b391d7334c097f1dcdeb00e874528aed2adec7dfbed5c940fd6` | 3.3 campaign |
| `HOPDIAG34_USB.bin` | `375df0b3e2b547560d53730ba8dfbaac6333156556d7936f1bb19f275aab5acc` | 3.4 EXP1–4 |
| `HOPDIAG341_USB.bin` | `b543dba4876fd94242b6e352382b05190e8aac538d8483d682d399a6b4441a19` | 3.4.1 A–F (rebuild verified) |
| serial variants, `HOPDIAG3_USB.bin`, `V11REF.bin` | see `SHA256SUMS.txt` | built alongside, not used for the reported data |

**Build configuration:**
- arduino-cli 0.32.2;
- `multi4in1:STM32F1:multistm32f103cb` (core 1.3.1);
- xpack arm-none-eabi-gcc 8.3.1-1.4;
- AETR, MULTI_AIR, only SGF22 and BAYANG compiled, `F35_HOPDIAG` (+ `F35_HOPDIAG_USB`).

Scripts and flags are in `firmware/build/`.

## Host tools

The revisions match the folders on the PC:

| Revision | PC folder | Used for |
|---|---|---|
| `host` | `hopdiag341/host/` | prepared 3.4.1 |
| `host_r2` | `hopdiag341/host_r2/` | A–D (bindrows pre/post throttle, four outcomes) |
| `host_r3` | `hopdiag341/host_r3/` | F (three-row bindrows), analyzer tx_row fix, f35sr_e2 |

- Each matches, file for file, the 3.4.1 branch's `tools/hopdiag_host/*.py` at `a91f73b4` / `6a335baa` / `0acc1a85` respectively (verified by byte comparison).
- Older tool versions are in `hopdiag31`–`hopdiag34` in the tree.

## Preregistrations

Preregistrations are in `records/hdbridge/declarations/` (25 files). Each states its local declaration time; the order is in the findings report and the audit.

## Cross-family reference

Grok's census, working-repository commit `2658208a43c9ade6544f681473116c510c2a702b` (later revision `8489e750a9fcf92989abde1233e319f640614613`). The `8489e750` version of `research/UPSTREAM_MOD4_CENSUS/` is included in this repository unchanged.

## Historical record

`proposal/capture-analysis:docs/SAYZON_F35_RX03.md` and commit `f192b16258fbab0b4455826c43a0eb38d99c3ca1` (DIY fork, 2026-12-09) cover the RX03 08 01 92 bind failure.

## Working repository

Earlier analyses and the preservation archive are kept in a private working repository. The commits cited in this package (`6e624664`, `2658208a`, `8489e750`, `a7dd31e3`, `7284e09c`) are commits of that repository.
