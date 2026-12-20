"""Capture check, specification hdng-capture-check/2: the Python reference implementation and the JavaScript
implementation (contrib/web/capture_check.js) both reproduce the frozen golden vectors exactly; the evaluation cases
give their hand-written verdicts; no useful recording is rejected and no insufficient one accepted; instructions are one
short sentence group without RF terms; the validator reads no protocol knowledge. Development cases, not held-out."""
import os, shutil, subprocess, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(H)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(H, "hdcoll"))
import eval_capture_check as E  # noqa: E402
import capture_check as CC  # noqa: E402

fails = 0
def check(c, m):
    global fails
    print(("ok   " if c else "FAIL ") + m); fails += 0 if c else 1

src = open(CC.__file__, encoding="utf-8").read() + open(os.path.join(ROOT, "contrib", "web", "capture_check.js"), encoding="utf-8").read()
check("import hyp" not in src and "protocols(" not in src and "fingerprint" not in src.lower(), "neither implementation reads protocol knowledge")
check(all(r["verdict"] in CC.SPEC["verdicts"] for r in CC.SPEC["reasons"].values()), "every reason code maps to a declared verdict")
if not E.available():
    print("SKIPPED (vectors and evaluation): research recordings not in this copy")
    print("FAILURES: %d" % fails); sys.exit(1 if fails else 0)
r = E.run()
m = r["metrics"]
for x in r["rows"]:
    check(x["match"], "%s/%s (%s): expected %s, got %s" % (x["session"], x["case"], x["step"], x["expected"], x["verdict"]))
check(m["false_rejections"] == 0 and m["false_acceptances"] == 0, "no false rejection, no false acceptance: %s" % m)
check(all(x["instruction"] for x in r["rows"] if not x["accepted"]), "every rejected recording comes with an instruction")
check(all(not any(w in (x["instruction"] or "").lower() for w in ("crc", "sync word", "baud", "byte", "hex", "address")) for x in r["rows"]),
      "instructions use no RF or protocol terms")
g = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "make_capture_check_golden.py"), "--check"], capture_output=True, text=True)
check(g.returncode == 0, "Python reproduces the golden vectors: %s" % g.stdout.strip().splitlines()[0])
node = shutil.which("node")
if node:
    j = subprocess.run([node, os.path.join(ROOT, "contrib", "web", "test_capture_check_golden.js")], capture_output=True, text=True)
    check(j.returncode == 0, "JavaScript reproduces the golden vectors: %s" % j.stdout.strip().splitlines()[-1])
else:
    print("SKIP JavaScript implementation: node not installed")
print("FAILURES: %d" % fails); sys.exit(1 if fails else 0)
