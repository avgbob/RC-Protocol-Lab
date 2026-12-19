# HOPDIAG-NG Independent Engineering Audit — Documentation Package

**Package date:** Saturday, December 19, 2026 (America/New_York, UTC-5)
**Prepared by:** independent engineering review (Rex), for hand-off to other agents.
**Contents:** documentation only. No implementation files, firmware, captures, logs or archives are included. Publishing this package changed no implementation file and merged no branch.

## Purpose

This package lets reviewers who cannot see the original audit conversation read the complete independent engineering audit of HOPDIAG-NG, Addendum A (the operator-supplied MPM-v2 archive), the proposed instrument contract and observation envelope as standalone JSON Schemas, and the integration recommendations. It separates interfaces that are **already implemented** from interfaces that are **proposed and not yet implemented**.

## Files

| File | Description |
|---|---|
| `README.md` | This manifest, source commit table, implemented-vs-proposed table, currency note. |
| `ENGINEERING_AUDIT_AND_ARCHITECTURE.md` | Complete independent audit, Sections 1–7 (repository/branch map, architecture, data contract, integration plan, validation matrix, risks and beta blockers, highest-value next task). Scrubbed of local paths. |
| `ADDENDUM_A_MPMV2_ARCHIVE_AUDIT.md` | Standalone Addendum A: `raphaelcoeffic/mpmv2` @ `cb6da608` byte-for-byte verification, 0-diff `mpm_bench_capture.py`, live `MPMV2_DIR` test passes, 13-file log inventory (PII warning for `F35_capture.txt`), plan impact. |
| `INTEGRATION_RECOMMENDATIONS.md` | Standalone Sections 4–7: milestones M1–M7 with acceptance tests, validation matrix, corpus findings, beta blockers, highest-value next task, plus a currency note. |
| `schemas/hdng-instrument-contract-v3.schema.json` | **PROPOSED — NOT YET IMPLEMENTED.** JSON Schema (draft 2020-12) for `InstrumentCapabilityDescriptor` (`hdng-instrument-caps/3`), `AcquisitionRequest` and `CommandLogEntry`, with mapping notes from implemented `hdng-instrument-caps/1`, `hdng-instrument-capabilities/2` and `hdng-session/1`. |
| `schemas/hdng-observation-envelope-v1.schema.json` | **PROPOSED — NOT YET IMPLEMENTED.** JSON Schema for `NormalizedObservationEnvelope` (`hdng-observation/1`): record types `raw_frame`, `payload_frame`, `rssi_bin`, `rssi_burst`; clock domains; provenance; outcomes; mapping from implemented `.lines` line formats. |
| `schemas/examples/mpmv2-zbdongle-p.caps-v3.example.json` | **PROPOSED EXAMPLE.** Sonoff ZBDongle-P / MPM-v2 descriptor in the proposed v3 shape, derived from the implemented `hdng-instrument-caps/1` file. |
| `schemas/examples/irx4-rx.caps-v3.example.json` | **PROPOSED EXAMPLE.** IRX4 Plus receive-only descriptor in the proposed v3 shape, derived from the implemented `hdng-instrument-capabilities/2` file. |
| `SHA256SUMS.txt` | SHA-256 of every other file in this directory (paths relative to this directory). |

## Source commits referenced

| Repository | Ref | Commit | Role in the audit |
|---|---|---|---|
| `avgbob/RC-Protocol-Lab` | `main` | `547b66890340cf5c2d693f2a010feeab0dd5b697` | Base; this documentation branch is created from it. |
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-ng-irx4-beta` | `6d128e8a8aac9d23003c4acaa7cbead9106e8d2b` | **Audit baseline** (`0.3.0-candidate`). |
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-ng-irx4-beta` | `62bcc3187a5cc37c08d4307957a1b3f51173b6a5` | `hypotheses/2` (after baseline; spot-checked only). |
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-ng-irx4-beta` | `3bdb73b31d540ec83a98764410c1ab4c0a74c19c` | `0.3.1-candidate`: optional MPM-v2 instrument, `hdng-session/1` capture-record format (after baseline; spot-checked only). |
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-ng-irx4-beta` | `5889df18a730eb279e4b4660e6b6449d8a71bd4c` | Test changes incl. missing-`MPMV2_DIR` refusal (after baseline; spot-checked only). |
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-ng-irx4-beta` | `fee04ac6f3af13e085bd49611a4c08a8c3b80f1c` | Branch head at packaging time; subject of a separate, later audit not included here. |
| `avgbob/RC-Protocol-Lab` | `codex/hopdiag-corpus` | `3ad89dc275e37d759153befcf5700871db0ee015` | Codex corpus commits (archive members inventoried, stop-only transcript classified); not merged into `irx4-beta`. |
| `avgbob/RC-Protocol-Lab` | `codex/hopdiag-tx` | `8a18516e00769384065c7bc4b9c65fb5b1c41114` | Codex discovery-to-TX-profile bridge; not reviewed in this package. |
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-ng-auto-discover` | `02872938ef88123b0e05a1ffe6140bba30be0258` | Ancestor of `irx4-beta`. |
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-ng-phase1` | `01f25d8419d60044e30a9da0194dc381bd40d747` | Ancestor of `irx4-beta`. |
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-protocol-fingerprint-db` | `f8b09b24e8ec72fce3fa0956dbbeaac972393ac2` | Fingerprint DB branch. |
| `avgbob/RC-Protocol-Lab` | (fingerprint DB) | `7523828ae0399ce21853234f0afef73b0c96145c` | Commit at which the fingerprint DB was vendored into `hopdiag-ng/host/third_party/hopdiag_fingerprints/`. |
| `avgbob/RC-Protocol-Lab` | `research/engineering-handoff-package` | `370a175a9d1140743e5ee6f983bd3b740596090a` | Parallel research branch. |
| `avgbob/RC-Protocol-Lab` | `research/hopdiag-deterministic-discovery` | `404a7ff4a0950945d539fd61989650ba7f2fb68e` | Vendored deterministic engine. |
| `avgbob/RC-Protocol-Lab` | `research/sgf22-unified-family-architecture` | `9786c4e27ea3d234002f96aa4002ada60fe380b9` | Parallel research branch. |
| `avgbob/RC-Protocol-Lab` | `research/f35-stock-timing-completeness-20261217` | `f35ce5b6005d49c4fc1f666b1f54e6618b98117f` | Parallel research branch. |
| `avgbob/RC-Protocol-Lab` | `research/v11-v13-rf-performance-audit-20261217` | `e66781c705252c03e9fe7a037249616f89e16c69` | Parallel research branch. |
| `avgbob/DIY-Multiprotocol-TX-Module` | `master` | `39254e54c2b1cad575ae6eb1778d526e3c36a2e9` | Fork default branch. |
| `avgbob/DIY-Multiprotocol-TX-Module` | `xn297dump-auto-fixes` | `0a44b6ff98868c017fbf0b0df0f4a7a47d634e8c` | XN297Dump AUTO fixes. |
| `avgbob/DIY-Multiprotocol-TX-Module` | `experimental/kf8xx` | `acdf2798bc28d9f8aaebc8224b24933e7d6a6819` | KF8XX work. |
| `avgbob/DIY-Multiprotocol-TX-Module` | `sayzon-f35-v11-upstream-candidate` | `19d9455c026842604da8583bef4d9713f598a9bd` | F35 v11 candidate. |
| `avgbob/DIY-Multiprotocol-TX-Module` | `sayzon-f35-v13-experimental` | `0030585a9302fcad39c986c70af89b88bbd3eb58` | F35 v13 experimental. |
| `pascallanger/DIY-Multiprotocol-TX-Module` | `master` | `a4c78ca12124577f30b6369b7509590bfd8e283b` | Upstream MultiProtocol; XN297Dump / Scanner host-controllability check. |
| `raphaelcoeffic/mpmv2` | `main` (as pinned) | `cb6da60883eed6183e11b6d31d16efda0027a960` | Upstream MPM-v2 base of the operator-supplied archive (965/965 files byte-identical). |

## Already implemented vs proposed interfaces

| Interface | Status | Where (commit) |
|---|---|---|
| `hdng-instrument-caps/1` capability descriptor | **IMPLEMENTED** | `hopdiag-ng/host/instruments/caps/mpmv2-bench-zbdongle-p.json` (`6d128e8a`, unchanged at `fee04ac6`) |
| `hdng-instrument-capabilities/2` capability descriptor | **IMPLEMENTED** | `hopdiag-ng/host/irx4/caps/irx4-plus-hdng-rx.json` (`6d128e8a`, unchanged at `fee04ac6`) |
| `LiveInstrument` (adapts `mpmv2_bench_adapter.py` to the passive engine's `acquire(req)`) | **IMPLEMENTED** | `hopdiag-ng/host/passive/instruments.py` (`6d128e8a`) |
| `Mpmv2Bench` adapter, `Unwrapper`, TX guard | **IMPLEMENTED** | `hopdiag-ng/host/instruments/mpmv2_bench_adapter.py` (`6d128e8a`); needs an external mpm-v2 checkout |
| `Irx4Instrument`, `host/irx4/link.py` | **IMPLEMENTED (simulation-tested only)** | `hopdiag-ng/host/irx4/` (`6d128e8a`) |
| `ReplayInstrument`, `SynthInstrument` | **IMPLEMENTED** | `hopdiag-ng/host/passive/instruments.py` (`6d128e8a`) |
| Immutable collection store | **IMPLEMENTED** | `hopdiag-ng/host/hdcoll/store.py` (`6d128e8a`) |
| `hdng-session/1` capture record format (records + verbatim `.lines`) | **IMPLEMENTED** | `hopdiag-ng/docs/beta/CAPTURE_RECORD_FORMAT.md`, `host/hdcoll/` (from `3bdb73b3`) |
| MPM-v2 as optional session instrument in runner/GUI | **IMPLEMENTED in code from `3bdb73b3`** (after the audit baseline; hardware use of this path not evidenced) | `hopdiag-ng/host/hdcoll/runner.py`, `hopdiag-ng/app/hdng_app.py` |
| `hdng-import-blind/1` import analysis | **IMPLEMENTED** (separate from the shared passive engine) | `hopdiag-ng/host/imports/flow.py` |
| `hypotheses/2` with not-in-database alternative and instrument-limited experiments | **IMPLEMENTED from `62bcc318`** (after baseline) | `hopdiag-ng/host/hypotheses/hyp.py` |
| `hdng-instrument-contract/3` (contract family) | **PROPOSED — NOT YET IMPLEMENTED** | `schemas/hdng-instrument-contract-v3.schema.json` |
| `hdng-instrument-caps/3` unified capability descriptor | **PROPOSED — NOT YET IMPLEMENTED** | `schemas/hdng-instrument-contract-v3.schema.json`, `schemas/examples/*.json` |
| `hdng-acquisition-request/3` + `CommandLogEntry` | **PROPOSED — NOT YET IMPLEMENTED** | `schemas/hdng-instrument-contract-v3.schema.json` |
| `hdng-observation/1` `NormalizedObservationEnvelope` | **PROPOSED — NOT YET IMPLEMENTED** | `schemas/hdng-observation-envelope-v1.schema.json` |

### Known vocabulary differences to reconcile before adopting the proposal

- Provenance: proposal uses `HARDWARE-VALIDATED`; implemented `hdng-session/1` reserves `LIVE-VALIDATED`.
- Outcome: proposal uses `ok`, `empty_quiet`, `instrument_limit`, `no_response`, `device_reset`, `guard_refused`; implemented `hdng-session/1` uses `completed`, `refused`, `no_response`, `host_refused`, `device_error`, `corpus_gap`.
- Operator phase: proposal example uses `tx_only`, `bound_idle`, `control_step`; implemented records use `tx_off`, `tx_on`, `startup`, `link_*`, `rx_only`.

## Currency note

The audit text describes the `6d128e8a` baseline. Between that baseline and `fee04ac6`, MPM-v2 was wired into the collection runner and GUI as an optional instrument, the hypothesis layer gained a not-in-database alternative and instrument-limited experiment selection, and `codex/hopdiag-corpus` inventoried the previously unopened archive. See `INTEGRATION_RECOMMENDATIONS.md` for the spot-check table. A separate audit of `fee04ac6` was requested later and is **not** part of this package.

## Validation levels used

`simulated` (emulator / chip models / PTY), `recorded` (offline replay of earlier captures), `live-unvalidated` (live path not yet validated on hardware), `hardware-validated` (measured on the operator's hardware with evidence). At the audit baseline, no IRX4 receive-only path was hardware-validated.
