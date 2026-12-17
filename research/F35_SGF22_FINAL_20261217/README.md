# F35 / SGF22 final research package (2026-12-17)

This package is a complete, self-contained record of the SAYZON F35 receiver investigation on the IRX4 Plus module. It holds everything needed to check the results:
- the raw bench data;
- the preregistrations;
- the firmware and host tools that produced the data;
- the analyses and the audit.

Nothing here depends on temporary paths or on the bench PC.

## Read first

1. `EXECUTIVE_SUMMARY.md`: one page.
2. `F35_SGF22_FINAL_FINDINGS_20261217.md`: the full report.
3. `EVIDENCE_MATRIX_FINAL_20261217.md` / `.csv`: per identity and experiment.
4. `audit/FINAL_CORRECTNESS_AUDIT_20261217.md`: what was re-checked, and how.
5. `cross_family/CROSS_FAMILY_EVIDENCE.md`: summary of the cross-family census, which is in `research/UPSTREAM_MOD4_CENSUS/` of this repository.
6. `PASCAL_FINAL_TECHNICAL_UPDATE.md`: technical update for the MultiProtocol maintainer (see PR #1231).

## Layout

| Path | Content |
|---|---|
| `raw/f35bridge_tree_20261217.tar.xz` | The whole bench folder (`Downloads\f35bridge`): every raw serial/USB log, request, result, declaration, earlier result folder and bench-side copy of tools and binaries. 833 files: 816 originals plus 17 earlier transient snapshots |
| `raw/ORIGINAL_FILES_MANIFEST.tsv` | Per original file: path, size, SHA-256, PC modification time at inventory, and class (ORIGINAL / EARLIER_TRANSIENT_SNAPSHOT / DERIVED excluded) |
| `records/` | Uncompressed copies of the key text records from that tree: `hdbridge/declarations`, `hdbridge/results`, `hdbridge/done` (requests), `results_341`, `results_exp4`, `results_campaign`, `results_B1`, `results_92`, `results_97`, `results_97_confirm` |
| `firmware/hopdiag_diag_branches_incremental_from_V11.bundle` | Git bundle of the six diag branches. Its base, V11, is fetched from the public fork [avgbob/DIY-Multiprotocol-TX-Module](https://github.com/avgbob/DIY-Multiprotocol-TX-Module) (branch `sayzon-f35-v11-upstream-candidate`, commit `53c42b2f`) |
| `firmware/COMMIT_ID_MAP.tsv` | The fork's F35 commits were re-issued on 2026-12-17 with the GitHub no-reply author address. Trees are identical, so every build is unchanged. This table maps the commit IDs cited in the reports (for example V11 `7c1116f9`, HOPDIAG 3.4.1 `0acc1a85`) to the current ones (`53c42b2f`, `b051bf22`) |
| `firmware/hopdiag*_changed_files_*.tar.xz` | Files changed from V11 at each diag head (HOPDIAG3, 3.1, 3.2, 3.3, 3.4, 3.4.1) |
| `firmware/patches/series_7c1116f9_to_0acc1a85/` | All 29 diag commits as `git format-patch` (linear: 3 → 3.1 → 3.2 → 3.3 → 3.4 → 3.4.1) |
| `firmware/bin/` | Exact tested binaries (`.bin`) plus xz'd ELF and map for HOPDIAG3/3.1/3.2/3.3/3.4/3.4.1 (serial and USB) and V11REF |
| `firmware/build/` | Build scripts and configuration (`mkdiag.sh`, `mkdiag_usb.sh`, `undef_protocols.txt`, `flags.sh`, `merge.py`, protocol lists, link order, prebuilt core objects) |
| `analysis/host_tools_r3/` | Final host tool revision (`hdlab`, `hdconsole`, `hdagent`, `f35sr_*` analyzers). Revisions `host`/`host_r2` and the 3.2–3.4 tools are in the raw tarball |
| `analysis/harness_docs/` | `DESIGN`, `HOST_CONTROL`, `LOG_FORMAT`, `OPERATING`, `SMOKE_TEST`, `IDENTITY_MATRIX` |
| `analysis/reaudit_rows.py`, `reconcile_bindrows.py` | Independent raw-log row re-audit (stdlib only) |
| `analysis/build_evidence_matrix.py` | Computes the evidence-matrix arithmetic and writes the CSV/MD |
| `analysis/reproduce_audit.sh` | One command that re-runs the audit end to end |
| `audit/` | Audit report and its outputs |
| `SHA256SUMS.txt` | SHA-256 of every file in this package (except itself) |
| `PROVENANCE.md` | Where everything came from: commits, binaries, hosts and times |

## Reproduce the audit

Requirements: Linux, bash, tar, xz, python3 (standard library only) and sha256sum.

```bash
cd research/F35_SGF22_FINAL_20261217
bash analysis/reproduce_audit.sh /tmp/f35_audit     # any empty work directory
```

The script runs these steps:
1. Verifies `SHA256SUMS.txt`.
2. Extracts the raw tree and verifies every original file against the manifest.
3. Rebuilds every 3.4.1 row session from the raw logs and reconciles it with the host results.
4. Runs analyzer revisions r2 and r3 on every retain-one log.
5. Re-runs the C2 selector and E2 timing analyses.
6. Rebuilds the evidence matrix and compares it with the committed one.

Expected: every check prints ok/identical, and the C2 and E2 statistics match the preserved values exactly (the permutation tests use fixed seeds).

## Recover the firmware source

```bash
git init hopdiag && cd hopdiag
git fetch https://github.com/avgbob/DIY-Multiprotocol-TX-Module sayzon-f35-v11-upstream-candidate   # V11 7c1116f9
git bundle verify ../firmware/hopdiag_diag_branches_incremental_from_V11.bundle
git fetch ../firmware/hopdiag_diag_branches_incremental_from_V11.bundle 'refs/heads/*:refs/heads/*'
git checkout diag/f35-hopdiag341-20261217     # b051bf22 (cited in the reports as 0acc1a85; see firmware/COMMIT_ID_MAP.tsv)
```

The patch series in `firmware/patches/` applies to V11 with `git am` as an alternative.

## Rebuild a binary (checked: `HOPDIAG341_USB.bin` reproduces `b543dba4…` exactly)

1. Install the toolchain:
   - `arduino-cli` 0.32.2;
   - board package `multi4in1:STM32F1` 1.3.1;
   - xpack arm-none-eabi-gcc 8.3.1-1.4.
2. The scripts expect them under `~/.arduino15/packages` (see `firmware/build/flags.sh`).
3. Unpack `firmware/build/fwbuild_core_objects.tar.xz` and `kit_core_objects.tar.xz`.
4. Point `KIT` in `mkdiag_usb.sh` at the kit directory, then run:

```bash
mkdir -p fwbuild/out && cp firmware/build/fwbuild_aux/* fwbuild/ && cp firmware/build/mkdiag_usb.sh firmware/build/undef_protocols.txt .
bash mkdiag_usb.sh <checkout of diag/f35-hopdiag341-20261217> HOPDIAG341_USB hopdiag341-usb
sha256sum fwbuild/out/HOPDIAG341_USB.bin
```

## Safety and scope

- These binaries are bench diagnostics, not flight firmware.
- They keep every throttle interlock.
- INIT AUTO requires an explicit operator confirmation that the motors are physically disconnected.
- Production firmware, V11, V12 and upstream PR #1231 were not modified by this work.

## Public-release changes to this package

Compared with the bench-day package (commit `6e624664` in the original working repository), this public copy:
- removes the full-history firmware bundle and the V11 source tarball (V11 is in the public fork; the diag-branch bundle and patch series are kept). The bundle carries the re-issued commits listed in `firmware/COMMIT_ID_MAP.tsv`;
- replaces the Windows user folder name with `<user>` in two files of the raw bench archive (`bridge.log`, `AB_pack/README_AB_BRIDGE.md`). The manifest marks both as `ORIGINAL_REDACTED`, with the hashes of the redacted files;
- removes earlier unposted drafts and the remote-refs listing of the working repository.
