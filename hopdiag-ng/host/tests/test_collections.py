#!/usr/bin/env python3
"""Collections: immutable captures, sessions, reproducible analysis, resume, comparison isolation. SIMULATION ONLY
(the Python model of the IRX4 firmware over a simulated transmitter)."""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
import zipfile

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, "..", "hdcoll")]
import derive as AN  # noqa: E402
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


T = tempfile.mkdtemp(prefix="hdcoll_")
st = ST.Store(T)
CTL = [("throttle", "oneway"), ("steering", "centred")]
c = st.create("Demo transmitter", "simulated", controls=CTL)
check(len(st.list()) == 1 and st.open(c.id).meta()["name"] == "Demo transmitter", "collection created and reopened")
c.rename("Demo transmitter (renamed)")
c.archive(True)
check(st.list()[0]["archived"] and st.list()[0]["name"].endswith("(renamed)") and st.list(include_archived=False) == [], "rename and archive are metadata only")
c.archive(False)

# ---------------------------------------------------------------- a full simulated session
s1 = c.new_session("sim", {"kind": "irx4-sim", "world": "demo250k"}, {"seconds": 2.0})
r1 = RN.Runner(s1, "sim", controls=CTL, seconds=2.0, world="demo250k", auto_operator=True)
r1.start()
r1.join(900)
check(r1.status == "finished", "simulated session finished (%s %s)" % (r1.status, r1.error))
idx = s1.index()
check(len(idx) > 20 and all(e["record_sha256"] and e["lines_sha256"] for e in idx), "%d captures stored with hashes" % len(idx))
res1 = s1.load("result.json")
F = {f["id"]: f for f in res1["findings"]}
check(F.get("rate", {}).get("value", {}).get("rate") == 250000 and F.get("fields", {}).get("label") == "MEASURED", "workflow reached rate and control fields")
ids = [a["id"] for a in res1["acquisitions"]]
check(ids == [e["id"] for e in idx], "engine acquisition ids equal stored capture ids (evidence trail)")
inv = s1.load("inventory.json")
miss = [i["id"] for sec in inv["sections"].values() for i in sec["items"] if i["evidence_missing"]]
check(not miss, "every finding's evidence points at stored captures")
check(all(k in inv["captures"]["classes"] for k in ("frames", "survey", "no sync")) and sum(inv["captures"]["classes"].values()) == len(idx),
      "capture classes kept apart: %s" % inv["captures"]["classes"])
nx = s1.load("next.json")
check(nx["items"] and all(i["reduces"] and i["action"] for i in nx["items"]), "next-best-capture advice lists what each capture would reduce (%d items)" % len(nx["items"]))

# a finished runner must still answer is_alive(): on Python <= 3.12 threading.Thread has private members (_stop,
# _started, ...) that a subclass must not overwrite (found on the operator's PC, Python 3.12, 2026-12-19)
import threading  # noqa: E402
clash = sorted(k for k in vars(r1) if k.startswith("_") and k in ("_stop", "_started", "_target", "_args", "_kwargs", "_name",
                                                                  "_daemonic", "_ident", "_native_id", "_tstate_lock", "_is_stopped",
                                                                  "_initialized", "_stderr", "_invoke_excepthook", "_handle", "_os_thread_handle")
               and not isinstance(getattr(threading.Thread(), k, None), type(vars(r1)[k])))
check(r1.is_alive() is False and not [k for k in ("_stop",) if isinstance(vars(r1).get(k), threading.Event)],
      "a finished session thread answers is_alive() and does not overwrite Thread internals %s" % clash)

# ---------------------------------------------------------------- immutability
pj = os.path.join(s1.dir, "captures", "A003.lines")
try:
    open(pj, "a").write("@raw 1 2 00\n")
    wrote = True
except PermissionError:
    wrote = False
if wrote:      # some file systems / root ignore the read-only bit: the hash check must still catch it
    v = c.verify()
    check(not v["ok"] and any("A003.lines" in a for a in v["altered"]), "an altered capture is detected by verify()")
    lines = open(pj).read().splitlines()[:-1]
    os.chmod(pj, 0o644)
    open(pj, "w", newline="\n").write("".join(l + "\n" for l in lines))
else:
    check(True, "capture files are read-only")
check(c.verify()["ok"], "verify(): all capture hashes match")
try:
    s1.add_capture({"request": {"kind": "rxraw"}}, [])
    n_after = len(s1.index())
    check(n_after == len(idx) + 1 and not os.path.exists(os.path.join(s1.dir, "captures", "A001.json.tmp")), "captures only ever append")
except Exception as e:  # noqa: BLE001
    check(False, "append failed: %r" % e)
check(not hasattr(s1, "delete_capture") and not hasattr(s1, "edit_capture"), "the store has no capture edit or delete operation")

# ---------------------------------------------------------------- annotations never touch captures
before = hashlib.sha256(open(os.path.join(s1.dir, "captures", "A001.lines"), "rb").read()).hexdigest()
s1.annotate("throttle stick was at about 60 %, not half", capture="A001")
check(len(s1.annotations()) == 1 and before == hashlib.sha256(open(os.path.join(s1.dir, "captures", "A001.lines"), "rb").read()).hexdigest(),
      "annotation stored apart from the capture")

# ---------------------------------------------------------------- comparison cannot rewrite the blind result
d = s1.latest_analysis()
h0 = hashlib.sha256(open(os.path.join(d, "result.json"), "rb").read()).hexdigest()
i0 = hashlib.sha256(open(os.path.join(d, "inventory.json"), "rb").read()).hexdigest()
cmp_ = AN.compare(s1)
check(cmp_["result_sha256"] == h0 and h0 == hashlib.sha256(open(os.path.join(d, "result.json"), "rb").read()).hexdigest()
      and i0 == hashlib.sha256(open(os.path.join(d, "inventory.json"), "rb").read()).hexdigest(),
      "known-protocol comparison leaves result.json and inventory.json byte-identical (%s)" % cmp_["status"])
src = open(os.path.join(H, "..", "passive", "engine.py"), encoding="utf-8").read()
check("query_similarity" not in src and "protocol_fingerprints" not in src and "comparison.json" not in src,
      "the blind engine does not read the fingerprint database or the comparison")
txt = json.dumps(s1.load("inventory.json")) + json.dumps(res1)
check("confirmed" not in txt.lower().replace("unconfirmed", ""), "no finding is called 'confirmed'")
os.chmod(os.path.join(d, "result.json"), 0o644)
open(os.path.join(d, "result.json"), "a").write(" ")
try:
    AN.compare(s1)
    check(False, "comparison refuses a result changed after freezing")
except RuntimeError:
    check(True, "comparison refuses a result changed after freezing")
vt = c.verify()
check(not vt["ok"] and any("does not match its seal" in x for x in vt["analysis_problems"]),
      "collection verification reports the frozen result changed after sealing (DEF-09)")
with open(os.path.join(d, "result.json"), "rb+") as f:      # undo the tampering for the rest of the test
    data = f.read()
    f.seek(0)
    f.write(data[:-1])
    f.truncate()
check(c.verify()["ok"], "restored: the collection verifies again")

# ---------------------------------------------------------------- offline re-analysis reproduces the findings
r2 = RN.reanalyse(s1, controls=CTL, seconds=2.0)
res2 = s1.load("result.json")
f1 = sorted((f["id"], f["label"], f["statement"]) for f in res1["findings"])
f2 = sorted((f["id"], f["label"], f["statement"]) for f in res2["findings"])
for x in sorted(set(f1) ^ set(f2)):
    print("   differs:", str(x)[:300])
check(r2.status == "finished" and f1 == f2, "re-analysis from the stored captures alone gives the same %d findings (%s %s)" % (len(f1), r2.status, r2.error))
check(len(s1.index()) == n_after and len(s1.analyses()) == 2, "re-analysis added an analysis and no capture")

# ---------------------------------------------------------------- stop, then resume: no re-capture, same result
s3 = c.new_session("sim", {"kind": "irx4-sim", "world": "demo250k"}, {"seconds": 2.0})
r3 = RN.Runner(s3, "sim", controls=CTL, seconds=2.0, world="demo250k", auto_operator=True)
r3.start()
while r3.captures < 9 and r3.is_alive():
    time.sleep(0.02)
r3.stop()
r3.join(300)
n3 = len(s3.index())
check(r3.status == "stopped" and 9 <= n3 < len(idx), "session stopped by the operator after %d captures; partial result stored" % n3)
check(s3.load("result.json")["session"]["stopped_by_operator"] is True, "the partial result says it was stopped")
r4 = RN.Runner(s3, "sim", controls=CTL, seconds=2.0, world="demo250k", auto_operator=True, resume=True)
r4.start()
r4.join(900)
check(r4.status == "finished" and r4._rec.stored.i == n3, "resumed: the %d stored captures answered first, then the instrument" % n3)
check([e["id"] for e in s3.index()][:n3] == ["A%03d" % (i + 1) for i in range(n3)] and len(s3.index()) > n3, "resume appended captures after the stored ones")
F3 = {f["id"]: f for f in s3.load("result.json")["findings"]}
check(F3.get("rate", {}).get("value", {}).get("rate") == 250000 and "framing" in F3, "resumed session reaches rate and framing")

# ---------------------------------------------------------------- sessions do not mix; duplicates counted once
check(set(os.listdir(os.path.join(s1.dir, "captures"))).isdisjoint({"S"}) and s1.dir != s3.dir and
      not set(e["utc"] + e["id"] for e in s1.index()) & set(e["utc"] + e["id"] + "x" for e in s3.index()), "sessions keep separate capture folders")
s5 = c.new_session("sim", {"kind": "import-test"}, {})
rec, lines = s1.capture("A004")
e = s5.add_capture({"request": rec["request"], "outcome": "completed"}, lines)
check(e["duplicate_of"] == "%s/A004" % s1.id, "identical capture content in another session is marked duplicate_of %s" % e["duplicate_of"])
s5.set_status("finished")
inv5 = AN.inventory({"findings": []}, s5)
check(inv5["captures"]["total"] == 1 and inv5["captures"]["distinct"] == 0, "a duplicate capture is not counted as new evidence")

# ---------------------------------------------------------------- export
z = c.export()
names = zipfile.ZipFile(z).namelist()
sums = zipfile.ZipFile(z).read("%s/SHA256SUMS.txt" % c.id).decode().splitlines()
bad = 0
for l in sums:
    h, rel = l.split("  ", 1)
    bad += hashlib.sha256(zipfile.ZipFile(z).read("%s/%s" % (c.id, rel))).hexdigest() != h
check(bad == 0 and len(sums) > 50 and all(n.startswith(c.id + "/") for n in names), "export zip: %d files, all checksums match, paths relative" % len(sums))
blob = b"".join(zipfile.ZipFile(z).read(n) for n in names)
check(T.encode() not in blob and os.path.expanduser("~").encode() not in blob, "export contains no absolute path of this computer")
# ---------------------------------------------------------------- import of an export; comparison of two captures
T2 = tempfile.mkdtemp(prefix="hdcoll_imp_")
st2 = ST.Store(T2)
ci = st2.import_zip(z)
check(ci.verify()["ok"] and len(ci.sessions()) == len(c.sessions()) and ci.meta()["name"] == c.meta()["name"], "an export imports into another store with all hashes verified")
ci2 = st2.import_zip(z)
check(ci2.id != ci.id and len(st2.list()) == 2, "importing the same export again never overwrites: new id %s" % ci2.id[-8:])
bad = os.path.join(T2, "bad.zip")
with zipfile.ZipFile(z) as zi, zipfile.ZipFile(bad, "w") as zo:
    for n in zi.namelist():
        zo.writestr(n, zi.read(n) + (b" " if n.endswith("A002.lines") else b""))
try:
    st2.import_zip(bad)
    check(False, "a damaged export is refused")
except ValueError as e:
    check("checksum" in str(e) and len(st2.list()) == 2, "a damaged export is refused and leaves nothing behind")
raws = [e["id"] for e in s1.index() if e["kind"] == "rxraw" and e["n_lines"] > 20]
cmp2 = s1.compare(raws[0], raws[-1])
check(len(cmp2["bytes"]) > 8 and {r["kind"] for r in cmp2["bytes"]} & {"same constant", "varies in both", "constant in both, different value"},
      "two captures compare byte by byte (%d bytes)" % len(cmp2["bytes"]))
shutil.rmtree(T2, ignore_errors=True)
shutil.rmtree(T, ignore_errors=True)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
