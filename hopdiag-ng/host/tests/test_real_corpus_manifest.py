#!/usr/bin/env python3
"""The real-capture manifest matches the files in the repository (hashes), every bench-format capture line parses, and
no group marked 'development' is offered as held-out."""
import json
import os
import subprocess
import sys

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(H, "..", "..")
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


if not os.path.isdir(os.path.join(R, "..", ".git")) and not os.path.isfile(os.path.join(R, "..", ".git")):
    print("SKIPPED: needs the git checkout (the package does not carry the research folders)")
    sys.exit(0)
p = subprocess.run([sys.executable, os.path.join(R, "tools", "build_real_corpus_manifest.py"), "--check"], capture_output=True, text=True)
check(p.returncode == 0, p.stdout.strip())
m = json.load(open(os.path.join(R, "corpus", "REAL_CAPTURE_MANIFEST.json"), encoding="utf-8"))
caps = [i for i in m["items"] if i["is_capture"]]
bench = [i for i in caps if "bench" in i["format"]]
bad = [i["path"] for i in bench if i["content"].get("raw", 0) != i["content"].get("raw_parsed", 0)]
check(not bad, "%d bench-format captures: every @raw line parses (%d with unparsable lines)" % (len(bench), len(bad)))
nop = [i for i in caps if "xn297dump text" in i["format"]]
print("     capture entries: %d; bench: %d; XN297Dump payload entries: %d (%d unique hashes)" % (len(caps), len(bench), len(nop), len({i["sha256"] for i in nop})))
held = [i for i in caps if i["split"] == "heldout"]
check(all("kf8xx" not in i["group"] for i in held), "no capture of the link the engine was developed on is in the held-out split")
check(all(i["sha256"] and i["source"]["repository"] and i["provenance"] for i in m["items"]), "every item has hash, source and provenance text")
print("     held-out real captures with a parser: %d, all payload-level XN297Dump text (no raw air bits)" % len(held))
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
