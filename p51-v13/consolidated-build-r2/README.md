# R2 consolidated P51 bench-only image (UNVALIDATED)

This is the consolidated image rebuilt with a source-faithful build pipeline. It is the first image in which every buildsrc change is compiled. It advertises the SGF22 **Option** field. Its instructions are identical to those of the hardware-tested image 6673e126; the two differ in one data byte.

| File | Content |
|---|---|
| `P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin` | firmware image, 63,060 bytes, SHA-256 in `EXPECTED_SHA256.txt` |
| `BENCH_PROVENANCE.json`, `build.log` | build A at source commit f8055a8: commands, compiler, board package, object hashes, translation-unit fidelity report, compiled headers |
| `firmware.elf`, `firmware.map` | for ELF decoding of the protocol table (`../tools/inspect_protocol_table.py`) |
| `BUILD_FIDELITY_AUDIT.md` | defect reproduction, per-file source audit, pipeline fix, RF-difference proof, corrections |
| `OPERATOR_VALIDATION_R2.md` | updated operator instructions (Stage 0 Option-field checks, then Stages A–D) |
| `bench_recorder.py`, `analyze_capture.py` | the consolidated recorder and analyser; the recorder checks the R2 image name and hash |
| `run_regression.sh` | full regression, including the build-fidelity tests |
| `logs/` | build B and legacy rebuild logs, reproducibility and RF-difference log, protocol-table decodes, source-fidelity audits, regression log |

The historical image `../consolidated-build/P51_BENCH_CONSOLIDATED_UNVALIDATED_AETR.bin` (6673e126) is preserved unchanged. It can be reproduced with `build_bench_reproducible.py --legacy-amalgamation`.

Rebuild (Linux, pinned toolchain):

```
python3 build_bench_reproducible.py --board <STM32F1/1.3.1> --gcc <xpack-arm-none-eabi-gcc-8.3.1-1.4/bin> --out <new dir> --name P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin
```
