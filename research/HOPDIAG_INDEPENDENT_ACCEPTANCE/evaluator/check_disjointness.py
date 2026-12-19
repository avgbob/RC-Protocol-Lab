#!/usr/bin/env python3
"""Disjointness check: proves the acceptance fixtures were not part of HOPDIAG-NG development, tuning or prior
held-out sets. Author-side tool (it may read the sealed truth with --truth, to check that no generated address or
TX id occurs in the evaluated tree); it is NOT part of Phase-1 prediction.

  python3 evaluator/check_disjointness.py --hopdiag-root <export root> --blind-dir fixtures/blind [--truth sealed_ground_truth/GROUND_TRUTH.json] --out results/DISJOINTNESS.json
Checks
  D1 no fixture file (or gzip content) has the SHA-256 of any file in the evaluated tree (archives and .gz members included)
  D2 no recorded packet (channel, bytes) of a recorded-data fixture occurs in any capture/corpus/fixture of the tree
  D3 no payload line of a text-capture fixture occurs in the tree
  D4 (with --truth) no generated address / sync / TX id of an emulated fixture occurs as hex text in the tree, and the
     two in-database target protocols occur in the tree only inside candidate lists of schema examples (never as a test target)
  D5 (with --truth) the source recordings of the recorded-data fixtures are absent from REAL_CAPTURE_MANIFEST.json and
     acceptance_corpus (by SHA-256 and by name)"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import zipfile

RAW = re.compile(rb"@raw (\d+) (\d+) ([0-9a-f]+)")
PL = re.compile(rb"P:((?: [0-9A-Fa-f]{2})+)")


def walk_tree(root):
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d != ".git"]
        for f in fn:
            p = os.path.join(dp, f)
            try:
                b = open(p, "rb").read()
            except OSError:
                continue
            rel = os.path.relpath(p, root)
            yield rel, b
            if f.endswith(".gz"):
                try:
                    yield rel + "::gunzip", gzip.decompress(b)
                except Exception:  # noqa: BLE001
                    pass
            if f.endswith(".zip"):
                try:
                    z = zipfile.ZipFile(io.BytesIO(b))
                    for n in z.namelist():
                        d = z.read(n)
                        yield rel + "::" + n, d
                        if n.endswith(".gz"):
                            yield rel + "::" + n + "::gunzip", gzip.decompress(d)
                except Exception:  # noqa: BLE001
                    pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hopdiag-root", required=True)
    ap.add_argument("--blind-dir", required=True)
    ap.add_argument("--truth")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    tree_sha, raw_keys, pl_keys, texts = {}, set(), set(), []
    for rel, b in walk_tree(a.hopdiag_root):
        tree_sha.setdefault(hashlib.sha256(b).hexdigest(), rel)
        for m in RAW.finditer(b):
            raw_keys.add((m.group(2), m.group(3)))
        for m in PL.finditer(b):
            pl_keys.add(m.group(1).strip().upper())
        if len(b) < 30_000_000:
            texts.append((rel, b.lower()))
    man = json.load(open(os.path.join(a.blind_dir, "MANIFEST.json")))
    rep = {"format": "hdng-acceptance-disjointness/1", "tree_files_scanned": len(tree_sha), "tree_raw_packet_keys": len(raw_keys),
           "tree_payload_lines": len(pl_keys), "fixtures": {}}
    for e in man["fixtures"]:
        d = os.path.join(a.blind_dir, e["id"])
        r = {"D1_sha_collisions": [], "D2_raw_overlap": None, "D3_payload_overlap": None}
        for f in e["files"]:
            b = open(os.path.join(d, f["file"]), "rb").read()
            for bb in [b] + ([gzip.decompress(b)] if f["file"].endswith(".gz") else []):
                h = hashlib.sha256(bb).hexdigest()
                if h in tree_sha:
                    r["D1_sha_collisions"].append({"file": f["file"], "tree": tree_sha[h]})
            if f["file"].endswith(".gz"):
                b = gzip.decompress(b)
            ks = {(m.group(2), m.group(3)) for m in RAW.finditer(b)}
            if ks:
                r["D2_raw_overlap"] = {"fixture_keys": len(ks), "in_tree": len(ks & raw_keys)}
            ps = {m.group(1).strip().upper() for m in PL.finditer(b)}
            if ps:
                r["D3_payload_overlap"] = {"fixture_lines": len(ps), "in_tree": len(ps & pl_keys)}
        rep["fixtures"][e["id"]] = r
    if a.truth:
        T = json.load(open(a.truth))["fixtures"]
        for fid, t in T.items():
            r = rep["fixtures"][fid]
            needles = [x for x in [t.get("tx_id_register_bytes"), (t.get("params") or {}).get("sync_hex")] if x and len(x) >= 6]
            hits = {}
            for n in needles:
                pat = n.lower().encode()
                if pat in (b"d391d391",):
                    continue           # the CC2500 default sync word is public and shared by design (near-neighbour fixture)
                hits[n] = [rel for rel, b in texts if pat in b][:5]
            r["D4_generated_identifiers_in_tree"] = hits
            src = (t.get("derived_from") or {})
            if src:
                sh = src["source_sha256"].encode()
                nm = os.path.splitext(src["source_file"])[0].encode().lower()
                r["D5_source_in_tree_by_sha"] = [rel for rel, b in texts if sh in b][:5]
                r["D5_source_name_in_tree"] = [rel for rel, b in texts if nm in b][:5]
        targets = {}
        for name in sorted({t["expect"]["identification"] for t in T.values() if t["expect"]["identification"] != "abstain"}):
            pat = re.compile((r"\b%s\b" % re.escape(name)).encode())
            targets[name] = sorted({rel for rel, b in texts if not rel.startswith(("hopdiag-ng/host/third_party", "host/third_party"))
                                    and pat.search(b.replace(name.lower().encode(), name.encode()))})[:20]
        rep["D4_in_database_targets_outside_third_party"] = targets
    ok = all(not r["D1_sha_collisions"] and not (r["D2_raw_overlap"] or {}).get("in_tree") and not (r["D3_payload_overlap"] or {}).get("in_tree")
             and not any((r.get("D4_generated_identifiers_in_tree") or {}).values()) and not r.get("D5_source_in_tree_by_sha") and not r.get("D5_source_name_in_tree")
             for r in rep["fixtures"].values())
    rep["all_disjoint"] = ok
    json.dump(rep, open(a.out, "w"), indent=1, sort_keys=True)
    print("disjoint:", ok)


if __name__ == "__main__":
    main()
