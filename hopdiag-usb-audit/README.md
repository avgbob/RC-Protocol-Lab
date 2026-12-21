# HOPDIAG USB-control regression audit and integration readiness

Offline audit. No hardware was flashed and no RF was transmitted. R2 is unchanged.

    GCC_BIN=<xpack bin> sh hopdiag-usb-audit/run_all.sh     # 36 offline tests

| # | Deliverable | File |
|---|---|---|
| 1 | Reuse audit | HOPDIAG_USB_REUSE_AUDIT.md |
| 2 | Defect regression matrix | KNOWN_DEFECT_REGRESSION_MATRIX.md |
| 3 | Provenance manifest | PROVENANCE_MANIFEST.json; audit §1 |
| 4 | Capability inventory | audit §2 |
| 5 | Build audit | audit §3 |
| 6 | Compiled-binary inspection | tools/inspect_binaries.py → results/binary_inspection.json |
| 7 | Scheduler audit | audit §4; tools/historical_overrun_scan.py → results/historical_overruns.json |
| 8 | USB transport audit | audit §5; tests/test_hopdiag_host_protocol.py |
| 9 | Radio-state audit | audit §6 |
| 10 | Automated tests | tests/ (4 files); run_all.sh |
| 11 | Differential results | audit §7: A vs B done; C to E not executed |
| 12 | Integration design | INTEGRATION_DESIGN.md; tools/p51ctl_model.py |
| 13 | Minimal patches | None justified yet (design §1; the scheduler fix needs a separate commit and build) |
| 14 | GUI command and capability specification | INTEGRATION_DESIGN.md §6; tests/vectors.json |
| 15 | Hardware validation checklist | HARDWARE_VALIDATION_CHECKLIST.md |
| 16 | Codex handoff | CODEX_HANDOFF.md |
| 17 | Development status | DEVELOPMENT_STATUS.md |
| 18 | Recovery bundles and manifests | delivered package (SHA256SUMS); receiver-sources/ |

`third_party/hopdiag341/` holds three unmodified files from hd/341 (blob IDs in BLOB_IDS.txt), used by the host-protocol tests.
