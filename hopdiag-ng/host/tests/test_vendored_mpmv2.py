#!/usr/bin/env python3
"""The vendored mpm-v2 host files (host/third_party/mpmv2_cb6da60) match their hashes, and, when a pinned checkout is
named by MPMV2_DIR, match it byte for byte. The adapter uses the vendored copy when MPMV2_DIR is unset."""
import hashlib
import os
import subprocess
import sys

H = os.path.dirname(os.path.abspath(__file__))
V = os.path.abspath(os.path.join(H, "..", "third_party", "mpmv2_cb6da60"))
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


rows = [l.split(None, 1) for l in open(os.path.join(V, "SHA256SUMS"), encoding="utf-8") if l.strip()]
bad = [f for h, f in rows if hashlib.sha256(open(os.path.join(V, f.strip()), "rb").read()).hexdigest() != h]
check(rows and not bad, "%d vendored files match SHA256SUMS %s" % (len(rows), bad))
d = os.environ.get("MPMV2_DIR")
if d:
    head = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    diff = [f.strip() for _, f in rows if f.strip() not in ("./LICENSE", "./README.md") and
            open(os.path.join(V, f.strip()), "rb").read() != open(os.path.join(d, f.strip()[2:]), "rb").read()]
    check(head.startswith("cb6da60") and not diff, "identical to the pinned checkout %s (%s)" % (head[:8], diff))
else:
    print("SKIP checkout comparison: MPMV2_DIR not set")
env = {k: v for k, v in os.environ.items() if k != "MPMV2_DIR"}
code = ("import sys; sys.path.insert(0, %r); import mpmv2_bench_adapter as A; print(A.mpmv2_dir())" % os.path.join(H, "..", "instruments"))
out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True).stdout.strip()
check(os.path.abspath(out) == V, "without MPMV2_DIR the adapter uses the vendored copy (%s)" % out)
code2 = "import sys; sys.path.append(%r); import serial; from serial.tools import list_ports; print(serial.__version__)" % os.path.join(V, "lib", "pyserial")
out = subprocess.run([sys.executable, "-I", "-c", code2], capture_output=True, text=True).stdout.strip()
check(out == "3.5", "vendored pyserial imports (version %s)" % out)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
