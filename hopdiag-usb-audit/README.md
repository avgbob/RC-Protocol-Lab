# HOPDIAG USB-control regression audit and integration readiness

Offline audit, then a minimal implementation. No hardware was flashed and no RF was transmitted. R2 is unchanged.

    GCC_BIN=<xpack bin> BOARD=<STM32F1/1.3.1> sh hopdiag-usb-audit/run_all.sh     # 80 offline tests

## Second round: implementation (see DEVELOPMENT_STATUS.md)

| Item | File |
|---|---|
| Protocol 1 contract | CONTROL_PROTOCOL.md |
| Control firmware (source tree, core header) | fw/control-src/Multiprotocol/P51_usb_control.h, SGF22_nrf24l01.ino (P51_USB_CONTROL) |
| Timer correction (separate tree) | fw/timerfix-src/Multiprotocol/Multiprotocol.ino (P51_TIMER_FIX) |
| Builds | fw/build_variants.py; images in fw/images/{ctl-on,tfix} with provenance |
| Python second implementation | tools/p51ctl_model.py |
| Executable harnesses | harness/p51ctl_harness.cpp, tools/emu_service.py, tools/emu_scheduler.py, tools/elf_fndiff.py |
| Tests | tests/test_p51ctl_firmware.py, test_model_vs_firmware.py, test_model_fixtures.py, test_phase_i.py, test_timer_fix.py, test_release_images.py, test_host_tool.py |
| Fixtures | tests/fw_vectors.json |
| Host tool (Windows/Linux) | host/p51ctl_host.py, host/Run-P51CTL.ps1 |
| First hardware test and R2 recovery | FIRST_HARDWARE_TEST.md |

## First round: audit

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
| 11 | Differential results | audit §7 (A vs B); C to E done offline on compiled code in round 2 (results/phase_i_*.json) |
| 12 | Integration design | INTEGRATION_DESIGN.md; tools/p51ctl_model.py |
| 13 | Minimal patches | Round 2: USBCTL1 control and TFIX1, as separate trees, commits and images |
| 14 | GUI command and capability specification | INTEGRATION_DESIGN.md §6; tests/vectors.json |
| 15 | Hardware validation checklist | HARDWARE_VALIDATION_CHECKLIST.md |
| 16 | Codex handoff | CODEX_HANDOFF.md |
| 17 | Development status | DEVELOPMENT_STATUS.md |
| 18 | Recovery bundles and manifests | delivered package (SHA256SUMS); receiver-sources/ |

`third_party/hopdiag341/` holds three unmodified files from hd/341 (blob IDs in BLOB_IDS.txt), used by the host-protocol tests.
