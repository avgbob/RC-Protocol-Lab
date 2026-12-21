# Review package: USBCTL3 (c4 r2, `fw=p51r2c4`)

For the independent Claude reviewer. Built like `usbctl-comparative`:
- `MANIFEST.json` holds the exact hashes of every binary, ELF, source tree, test tool, result set and document a reviewer needs;
- it is computed from the working tree by `tools/build_review_packages.py`, never typed by hand;
- `tools/build_review_packages.py --check` verifies it against a checkout.

| Start here | |
|---|---|
| Brief, commands, checklist map | `takeover/REVIEWER_HANDOFF_USBCTL3.md` |
| Authoritative rule | `hopdiag-usb-audit/CONTROL_PROTOCOL.md` §3.2 |
| Author results, cost, IV differential classification | `takeover/verification/USBCTL3_REPORT.md` |
| Your acceptance checklist | `openhands-research/usbctl-review/USBCTL3_ACCEPTANCE_CHECKLIST.md` (`c3da4a9`) |

**Status.**
- Author verification only. **Not accepted. HARDWARE-UNVALIDATED.**
- No flashing, no RF, no hardware request until your verdict.
- Every earlier image is preserved: c1, c2, c3x r1–r5, TFIX1 and the TI images.
- The c4 r1 image is preserved too, superseded by r2.
