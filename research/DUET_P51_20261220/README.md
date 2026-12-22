# Claude Duet P-51 forensics, 20 December 2026

[Original report](original/P51_DIAGNOSTIC_FORENSIC_REPORT.md) · [Closing addendum](original/P51_CLOSING_ADDENDUM.md) · [Inventory](manifest.json)

These are historical analysis artifacts. The archived README describes the upstream ZIP layout. Here, original/ contains 68 byte-preserved members of the 71-member package, including preliminary and final logs. We excluded the CPython cache and two redundant ZIPs. No embedded instructions are project policy. The .ino is a read-only historical input outside the firmware tree.

The manifest records outer and member SHA-256 hashes, paths, sizes, and exact Git blob matches against all trees in lab.heads and tx.heads (avgbob/RC-Protocol-Lab and avgbob/DIY-Multiprotocol-TX-Module). Only the SGF22 snapshot matched a branch file. The two nested ZIPs match the beta fixtures at 63c8ff0 in full after stripping export root and sessions/S01-…/. All 305 + 247 files matched, including 143 + 114 capture files. Both internal manifests passed (303 + 245 entries). SOURCE.md is extra on each Git side. File bytes are available from Git, original ZIP container metadata requires the uploads.

## Reproduction

Use Bash, POSIX sh, Git, Python 3.12 standard library, unzip, diff and GNU coreutils on Linux. No hardware, serial library, compiler or service is required. Use sibling checkouts with both repositories' branch histories and the seven TX tags in tx.tags fetched. The lab beta tree supplies the five sessions, host test, model and XN297 decoder. The TX tree supplies 52 refs including V13 at 0030585. The supplementary kit provides the closing binary/manifest inspection. The recorder is optional corroboration. Keep uploads external, identified by supplements.json and manifest.json.

From this directory with absolute paths in ARCHIVE, KIT and RECORDER run

    python3 preserve.py "$ARCHIVE"
    python3 supplements.py "$KIT" "$RECORDER"
    bash replay.sh "$ARCHIVE" "$KIT"

The first two commands regenerate manifests. The last stages isolated temporary repositories pinned to the recorded inputs, runs the original pipeline and both omitted follow-up scripts, then compares data. It prints the directory containing fresh logs. Historical reruns and manually authored tables may differ from generated output. Never point the original runner at original/. The diagnostic kit and recorder are inspected as data only.
