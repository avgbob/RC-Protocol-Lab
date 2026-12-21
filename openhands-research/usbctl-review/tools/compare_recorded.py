#!/usr/bin/env python3
"""Compare a re-run (OUTDIR) with the recorded review results (logs/). Exit 0 only if identical.
python3 compare_recorded.py <logs dir> <outdir>"""
import json, re, sys
from pathlib import Path
rec, new = Path(sys.argv[1]), Path(sys.argv[2]); ok = True
a, b = json.loads((rec / "results_adv.json").read_text()), json.loads((new / "results_adv.json").read_text())
if a == b: print(f"adversarial cases: IDENTICAL ({len(a)} results, {sum(r['result'] == 'FAIL' for r in a)} FAIL)")
else:
    ok = False; print("adversarial cases: DIFFER")
    for i in range(max(len(a), len(b))):
        x, y = (a[i] if i < len(a) else None), (b[i] if i < len(b) else None)
        if x != y: print("  recorded:", x, "\n  new:     ", y)
cost = lambda p: [re.sub(r"^\S+", "", l) for l in p.read_text().splitlines() if " max " in l]
if cost(rec / "adv_cost.txt") == cost(new / "adv_cost.txt"): print("instruction costs: IDENTICAL")
else: ok = False; print("instruction costs: DIFFER\n ", cost(rec / "adv_cost.txt"), "\n ", cost(new / "adv_cost.txt"))
print("REPRODUCED" if ok else "NOT REPRODUCED"); sys.exit(0 if ok else 1)
