#!/usr/bin/env python3
"""Step 5: adjacent-slot interval statistics for A0 and A1 (stock), per session. usage: p51_cadence.py DATA_DIR SESSION..."""
import json, os, statistics as st, sys
DATA = sys.argv[1]; out = {}
for s in sys.argv[2:]:
    ev = [json.loads(l) for l in open(os.path.join(DATA, "timelines", s + ".events.jsonl"))]
    by = {}
    for e in ev:
        if e["cls"] in ("A0", "A1"):
            by.setdefault(e["cap"], []).append(e)
    d = {"A0": [], "A1": [], "A0->A1": []}
    for es in by.values():
        es.sort(key=lambda e: e["t_us"])
        for a, b in zip(es, es[1:]):
            dt = b["t_us"] - a["t_us"]
            if 15000 < dt < 16800:
                k = a["cls"] if a["cls"] == b["cls"] else a["cls"] + "->" + b["cls"]
                d.setdefault(k, []).append(dt)
    out[s] = {k: ({"n": len(v), "median": st.median(v), "p05": sorted(v)[len(v)//20], "p95": sorted(v)[len(v)*19//20],
                   "min": min(v), "max": max(v)} if v else {"n": 0}) for k, v in d.items()}
    print(s, json.dumps(out[s]))
json.dump(out, open(os.path.join(DATA, "bind", "cadence.json"), "w"), indent=1)
