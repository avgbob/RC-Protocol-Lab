# e2: Milestone E DEVELOPMENT firmware rebuilt on USBCTL3 c4 r3 (`fw=p51r2e2`)

**Never flashed. Not reviewed. Not a candidate for hardware.** Its base, c4 r3 (`90b2833a…`), is still under independent review. A final Milestone E image is built only from an accepted base, and gets its own identity if anything changes.

- binary `P51_R2_E2_DEVELOPMENT_HW_UNVALIDATED_AETR.bin`: 73,228 bytes, sha256 `206e152865d86eaf616546289e7613d4d8f56a277f575430aabec4a5e5bd5fe4`
- source: `hopdiag-usb-audit/fw/control5-src`; toolchain pinned as for c4 r3 (`BENCH_PROVENANCE.json`)
- rebuild: `python3 hopdiag-usb-audit/fw/build_variants.py --board <pkg 1.3.1> --gcc <xPack 8.3.1-1.4 bin> --out <dir> --only e2 e2-off`
- `e2-off` (control not compiled in, and R2's own `XN297_EMU.ino` put back) is byte-identical to the published R2 image `e41004b8…`
- `XN297_EMU.ino` is changed by exactly commit `4e22a7981edd2ef1f7128b000002c5c61729a95f` of `avgbob/DIY-Multiprotocol-TX-Module`: sha256 `c17ee110abcef8cbd601555a8d7438af978c71d68ab0373e5b3651c9708e24af`

Contract: `milestone-e/RUNTIME_CONFIGURATION_CONTRACT.md` (draft 3). Tests: `milestone-e/tests/test_milestone_e.py`. The first image, `fw=p51r2e1` (`../e1`), was built from the same tree at commit `5fdfedc` and stays unchanged.
