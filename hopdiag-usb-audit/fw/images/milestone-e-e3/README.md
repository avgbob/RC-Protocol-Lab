# e3: Milestone E final build, submitted for review (`fw=p51r2e3`)

**Not accepted. Never flashed.** It goes to three independent reviews. Nothing here authorizes flashing or RF transmission.

- binary `P51_R2_E3_SUBMITTED_HW_UNVALIDATED_AETR.bin`: 73,228 bytes, sha256 `22e04745d1647f73c186cbda8ecd6a1efb98f66b64516ce9b9c463ad868cecd0`
- ELF (`firmware.elf.xz`, unpacked): sha256 `79ba372af542b6e259568263d057104124fd260e685e5befd8601b9f3e8cfdb3`. The ELF holds build paths, so a rebuild elsewhere gives the same binary but another ELF hash
- built from the clean commit `e43b5d81638025602a57501a5a5345d1e4620427` (`BENCH_PROVENANCE.json`, `source_tree_clean: true`), source `hopdiag-usb-audit/fw/control5-src`
- base: USBCTL3 c4 r3, accepted as software in emulation (`cfc12393ae764cc81afc64f365a16e2b5462f42d`, `90b2833a…`)
- against the development build `p51r2e2` (`../development/e2`, `206e1528…`) exactly one byte differs, at offset 0x115dc: the last character of the name
- rebuild: `python3 hopdiag-usb-audit/fw/build_variants.py --board <pkg 1.3.1> --gcc <xPack 8.3.1-1.4 bin> --out <dir> --only e3 e3-off`; `e3-off` (control not compiled in, R2's own `XN297_EMU.ino` put back) is byte-identical to the published R2 image `e41004b8…`

Contract: `milestone-e/RUNTIME_CONFIGURATION_CONTRACT.md` (draft 3). Test results: `milestone-e/results/e3/`.
