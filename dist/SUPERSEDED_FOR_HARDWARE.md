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
| `dist/P51-Hardware-Validation-Package.zip` (USBCTL2 `5a45c491…` + TFIX1 `b3be0d35…` + instrumented R2-TI `20f286c9…`, TFIX1-TI `7a81a75e…`, USBCTL2-TI `3ab1641f…`) | `26fc2a93ef415eb4e6393e5d7914dbcf6cf3541a1f1ab8beceaf3ccb1bcb962c` | 569,706 |
| `dist/RC-Protocol-Lab-GUI-review.zip` (c1 image no longer included; issue #4 build) | `0c85c68a21fa1576c8f79e1b07df5b8c181958d8b71d59b6bcba31669296a8a7` | 16,243,520 |

Earlier builds of the replacement, not superseded for any defect, only out of date:

- package `4cd6f6af…` (297,545 B): same USBCTL2 and TFIX1 images, no timing stages;
- package `1133230e…` (569,574 B): c3x stages gated on r4 (now r5);
- package `b6b64ab6…` (462,759 B): before the c3x stages and the revised overhead criteria;
- package `3c697dbc…` (459,984 B): same images; before the overhead cross-check and the gated TI-USBCTL2-LOAD stage;
- package `9957c219…` (459,579 B): same images; host layer before the stale-reply rule (DTR document G4);
- GUI review `26d3a7df…` (16,222,040 B): before the issue #4 checksum fix.

USBCTL2 was implemented and self-checked in one session. It needs a separate reviewer before hardware: `takeover/HARDWARE_READINESS.md`.
