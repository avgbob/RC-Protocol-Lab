# DEVELOPMENT_STATUS: HOPDIAG USB-control regression audit

Branch `claude/hopdiag-usb-regression-audit`, based on 4e31491 (P51 research head, verified on origin).

## Current phase
Phase A–C done (provenance, build method, compiled scheduler sequence). D–J in progress.

## Confirmed so far

**Sources.** The six HOPDIAG diag branches are fetched from `research/F35_SGF22_FINAL_20261217/firmware/hopdiag_diag_branches_incremental_from_V11.bundle` (base 53c42b2f = V11, rewritten-ID map in `COMMIT_ID_MAP.tsv`). 3.4.1 head: b051bf22 (original 0acc1a85).

**Compiled-binary findings** (`results/binary_inspection.json`, `tools/inspect_binaries.py`):
- The TIMER2 compare-race sequence is present in **all 13 HOPDIAG images, V11REF and R2**.
- USB command code is present only in the 3.2, 3.3, 3.4 and 3.4.1 `_USB` images.
- The 17 undefined symbols in every image are weak IRQ vectors (benign).
- Protocol tables match the configured protocols.

**Build method.** HOPDIAG's `merge.py` concatenates **all** `.ino` files, so it is not the R2 template-splice defect. Prototypes come from static lists, and the link flags demote unresolved symbols to warnings. No unresolved calls are present in the images.

**Historical hardware (F-35 bench, same module type).**
- Flight TX timeouts: about 25 per 100k slots (3.2), 1.6 per 100k (3.4.1).
- First packet after 16–128 ms powered-down gaps: TX timeout 72/72 (3.4) and 15/15 (3.3).
- With a 5 ms wake lead: TX complete at 520 µs in 21/21 L records (3.4.1).
- **Start-up depends on power-down duration (H-R1b).**

**HOPDIAG architecture.** Its service routine (USB intake, command execution, log formatting, statistics jobs) runs **inside the RF callback** after LISTEN. R2's runs in `loop()` idle time.

## Unresolved
- 3.3 session `raw_20261217_123617.log`: 4 SEND-to-SEND deviations of 32,441–32,443 µs. Similar magnitude to one timer revolution, not explained.

## Next action if interrupted
Continue with the USB transport audit (Phase D) and the matrix, using `/tmp/hd/core341.h`. Regenerate it with:

    git -C <fork> show hd/f35-hopdiag341-20261217:Multiprotocol/F35_hopdiag_core.h

## Reproduce

    python3 tools/inspect_binaries.py --gcc <xpack bin> --out results/binary_inspection.json
