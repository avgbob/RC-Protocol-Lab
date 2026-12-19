"""Capture validator (host/hdcoll/capture_check.py): every case of tools/eval_capture_check.py gets its expected verdict,
no useful recording is rejected and no insufficient one accepted; every non-valid verdict that asks for a repeat carries
one instruction; the validator reads no protocol database. Development cases, not held-out evidence."""
import os, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(H), "tools"))
sys.path.insert(0, os.path.join(H, "hdcoll"))
import eval_capture_check as E  # noqa: E402
import capture_check as CC  # noqa: E402

fails = 0
def check(c, m):
    global fails
    print(("ok   " if c else "FAIL ") + m); fails += 0 if c else 1

if not E.available():
    print("SKIPPED: research recordings not in this copy"); sys.exit(0)
src = open(CC.__file__, encoding="utf-8").read()
check("hyp" not in src.split("import")[1:2][0] if False else ("import hyp" not in src and "protocols(" not in src),
      "the validator imports no protocol knowledge")
r = E.run()
m = r["metrics"]
for x in r["rows"]:
    check(x["match"], "%s/%s (%s): expected %s, got %s" % (x["session"], x["case"], x["step"], x["expected"], x["verdict"]))
check(m["false_rejections"] == 0 and m["false_acceptances"] == 0, "no false rejection, no false acceptance: %s" % m)
check(all(x["instruction"] and len(x["instruction"]) < 260 for x in r["rows"] if not x["accepted"]),
      "every rejected recording comes with one short instruction")
check(all(not any(w in (x["instruction"] or "").lower() for w in ("crc", "sync word", "baud", "byte", "channel 2", "hex")) for x in r["rows"]),
      "instructions use no RF or protocol terms")
print("FAILURES: %d" % fails); sys.exit(1 if fails else 0)
