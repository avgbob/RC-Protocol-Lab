# e1: Milestone E DEVELOPMENT firmware (`fw=p51r2e1`)

**Never flashed. Not reviewed. Not a candidate for hardware.** Built from `hopdiag-usb-audit/fw/control5-src` at commit 4fd3be2 (clean tree) with the pinned toolchain of the c4 r2 candidate (`BENCH_PROVENANCE.json`).

- binary `P51_R2_E1_DEVELOPMENT_HW_UNVALIDATED_AETR.bin`: 72,164 bytes, sha256 `8b97eecd46dabc73df4370502408abcad891c3ef7a1a5c02e0705fcb30efdebe`
- `e1-off` (P51_USB_CONTROL not defined) is byte-identical to the published R2 image `e41004b8…`
- rebuild: `python3 hopdiag-usb-audit/fw/build_variants.py --board <pkg 1.3.1> --gcc <xPack 8.3.1-1.4 bin> --out <dir> --only e1 e1-off`

Contract: `milestone-e/RUNTIME_CONFIGURATION_CONTRACT.md`. Tests: `milestone-e/tests/test_milestone_e.py`.
