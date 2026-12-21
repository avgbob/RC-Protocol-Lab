# Superseded for new bench work by R2

`P51_BENCH_CONSOLIDATED_UNVALIDATED_AETR.bin` (SHA-256 `6673e126…6df6`) is kept unchanged as the **historical hardware-tested baseline**. It was built with the pre-R2 amalgamation. That amalgamation never compiled the `Multi_Protos.ino` change, so the SGF22 Option field is not advertised.

| Item | Detail |
|---|---|
| Unaffected by the defect | Its timing and integrity results; those code paths were compiled from buildsrc. |
| Cannot be exercised on this image | The option-dependent steps: A-3, A-4 and B-1 logging-off. |
| Replacement for new bench work | `../consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin` (`e41004b8…52e4`), following `../consolidated-build-r2/OPERATOR_VALIDATION_R2.md` |
| Evidence | `../consolidated-build-r2/BUILD_FIDELITY_AUDIT.md` |
