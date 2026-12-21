# SUPERSEDED FOR HARDWARE (2026-12-21 10:31)

**Do not flash or run anything from these on hardware:**
- `dist/P51-Hardware-Validation-Package.zip`, SHA-256 `01a1fcf109062d4b633ceee1a40ebda523320e6c3f479aa0673ede8ace6b93a9` (commit `b244232`);
- the USBCTL1 image it carries, `510b8ec18043cf885cc2b214fd402e7f6e239dc70f053851b131fee122d1d1cc`;
- `dist/RC-Protocol-Lab-GUI-review.zip`, `641a9e79bc4ebfd9befcc6eb284da8bf1ec16c08508de483d0255a8b9e7a26f1`, which also bundles that image.

**Reason:** the independent verification session (`claude/independent-research-verification`) confirmed defects in the USBCTL1 image:
- IV-F001: APPLY then STOP can leave a restart pending;
- IV-F002: USB control can restart non-SGF22 protocols;
- IV-F003: replayed replies carry stale cfg/epoch.

These are being reproduced and corrected on this branch. The images stay in the repository unchanged, as preserved evidence. The replacement package will be listed here with its own hash once it passes independent acceptance.

TFIX1 (`b3be0d35…`) is not affected by these findings. It is still held back with the rest of the package, so that both stages run from one accepted package.

## Replacement (2026-12-21, NOT YET CLEARED FOR HARDWARE)

| File | SHA-256 | Bytes |
|---|---|---:|
| `dist/P51-Hardware-Validation-Package.zip` (USBCTL2 `5a45c491…` + TFIX1 `b3be0d35…`) | `4cd6f6afbaecadf63c281c5b56f2d9cc71682f156a63fb2a3749b579a100ff21` | 297,545 |
| `dist/RC-Protocol-Lab-GUI-review.zip` (c1 image no longer included) | `26d3a7dfd2584fd5b36d59744fb43e1fc31067403aac7ec567b36680716c99f0` | 16,222,040 |

USBCTL2 was implemented and self-checked in one session. It needs a separate reviewer before hardware: `takeover/HARDWARE_READINESS.md`.
