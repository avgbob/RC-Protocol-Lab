#!/usr/bin/env python3
"""Run from a clone of avgbob/RC-Protocol-Lab: python3 review-packages/verify.py <package>
Re-hashes every file the package's MANIFEST.json names. Exit 1 on any mismatch."""
import hashlib, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_review_packages as B  # noqa: E402
name = sys.argv[1]
m = json.loads((ROOT / "review-packages" / name / "MANIFEST.json").read_text())
bad = 0
for k in ("binaries", "elfs", "fixtures", "documents"):
    for rel, v in m[k].items():
        got = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
        ok = got == v["sha256"]; bad += not ok
        print(("ok   " if ok else "FAIL ") + rel)
for rel, v in m["source_trees"].items():
    ok = B.tree(rel) == v; bad += not ok
    print(("ok   " if ok else "FAIL ") + rel + "/ (tree)")
print("VERIFIED" if not bad else f"{bad} MISMATCHES"); sys.exit(1 if bad else 0)
