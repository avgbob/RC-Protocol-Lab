#!/usr/bin/env python3
"""Rebuilds fixtures/ from an RC-Protocol-Lab tree at the audited commit and the register snapshot (stdlib only).
Usage: python3 build_fixtures.py ROOT register_snapshot.json [perturbation_results.json]"""
import hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); FIX = os.path.join(HERE, "fixtures")
sys.path.insert(0, HERE)
import measure_corpora as M  # noqa: E402

def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()

def dump(name, obj):
    with open(os.path.join(FIX, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, sort_keys=True); f.write("\n")

root, regp = sys.argv[1], sys.argv[2]
os.makedirs(FIX, exist_ok=True)
reg = json.load(open(regp))
dump("register_snapshot.json", reg)
dump("citations.json", [dict(c, id=e["id"]) for e in reg["defects"] for c in e["citations"]])
dump("hardware_metrics_expected.json", json.loads(json.dumps(M.measure(root), sort_keys=True)))
man = {}
for k, p in M.SOURCES.items():
    fp = os.path.join(root, p)
    man[k] = {"path": p, "sha256": sha(fp), "bytes": os.path.getsize(fp)}
dump("corpus_manifest.json", man)
dump("sim01_requests.json", [{"kind": "rssiscan", "first": 0, "last": 3, "ms": 20, "min_dbm": -90, "rate": 250000},
                             {"kind": "rssitrace", "ch": 10, "ms": 200, "min_dbm": -90, "rate": 250000, "gap": 30}])
if len(sys.argv) > 3:
    dump("perturbation_probe_recorded.json", json.load(open(sys.argv[3])))
print("fixtures written:", sorted(os.listdir(FIX)))
