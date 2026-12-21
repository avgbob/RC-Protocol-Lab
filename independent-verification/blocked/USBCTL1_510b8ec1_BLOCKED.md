# USBCTL1 510b8ec1: BLOCKED FOR HARDWARE

**Image:** `P51_R2_USBCTL1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin`, 67,716 bytes, SHA-256 `510b8ec18043cf885cc2b214fd402e7f6e239dc70f053851b131fee122d1d1cc` (source `ac04210`).

**Status:** blocked by the operator (2026-12-21) pending correction and independent acceptance. Reasons: IV-F001, IV-F002, IV-F003 (FINDINGS_REGISTER.md). The takeover session marked the same image SUPERSEDED FOR HARDWARE in `878127c`.

**Preserved, unchanged:**
- `hopdiag-usb-audit/fw/images/ctl-on/` (this branch and the takeover branch);
- `fixtures/usbctl1_510b8ec1.{bin,elf.xz}` here.

**Acceptance condition for a replacement:** `ELF=<candidate elf> sh run_regression.sh` passes; the takeover's own suites pass; the replacement is rebuilt from a committed tree with the pinned recipe.

The IV proposal image `e3d40cc6` is **not** a release: it exists to prove that the patch works.
