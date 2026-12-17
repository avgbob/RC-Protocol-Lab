# HOPDIAG source (versions 3.0 to 3.4.1)

HOPDIAG is the bench-only diagnostic firmware and host tooling used to measure how the SAYZON F-35 receiver re-acquires the hop sequence. All of the findings in `research/F35_SGF22_FINAL_20261217/` were produced with it.

> **Bench diagnostic, not flight firmware.** Use only with the motors physically disconnected. After an explicit operator confirmation it can command a small throttle step. Do not fly it.

## Layout

| Folder | Contents |
|---|---|
| `3.0/`, `3.1/`, `3.2/`, `3.3/`, `3.4/`, `3.4.1/` | Every file the version adds or changes compared with the V11 baseline, as readable source, in its original location: `Multiprotocol/` (firmware), `Lua_scripts/` (Q X7 script), `tools/hopdiag_host/` (logger, analyzers, console), `tools/hopdiag_sim/` (simulator and regression), `tools/hopdiag_build/` (build scripts), `docs/F35_HOPDIAG/` (design, operating and log-format notes) |
| `patches/` | One patch per version against V11. Apply with `git apply` on a checkout of V11 |
| `history/` | The commit list for each version, and the commit each version was taken from |
| `sim_logs_3.1_to_3.4.1/` | Simulator output logs (`tools/hopdiag_sim/out31/`), identical in 3.1 to 3.4.1, stored once here and left out of the version folders and patches |

The V11 baseline is commit `53c42b2f` on [`sayzon-f35-v11-upstream-candidate`](https://github.com/avgbob/DIY-Multiprotocol-TX-Module/tree/sayzon-f35-v11-upstream-candidate). The version folders hold only the files that differ from it, so a complete build tree is V11 plus one version folder (or V11 plus one patch).

## Versions

| Version | What it added |
|---|---|
| 3.0 | Autonomous test program, passive USB log, receiver interrogation |
| 3.1 | Frequency-matched X controls, isolated Mode M; Lua script without the table library (EdgeTX on the Q X7) |
| 3.2 | USB computer control, gated INIT, neutral payloads, payload-variation mode P; console agent |
| 3.3 | Retain-one mode S, INIT AUTO, bind-identity workflow, retain-one analyzers |
| 3.4 | Arbitrary identities (IDENT3), targeted retain, probe timing, frozen gaps up to 5 s |
| 3.4.1 | Custom-identity hop-row override (ROW), row-aware binding check (`bindrows`), F/L records, simulator radio power model |

## Binaries

Built binaries, ELF and map files for every version are in `research/F35_SGF22_FINAL_20261217/firmware/bin/`. The git history of these versions is in `research/F35_SGF22_FINAL_20261217/firmware/hopdiag_diag_branches_incremental_from_V11.bundle`.

## Licence

Firmware and tool source: GPL-3.0, like the DIY-Multiprotocol-TX-Module project it modifies (see `LICENSE`). Documentation: CC BY 4.0 (see `LICENSE-docs.md`).
