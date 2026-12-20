#!/usr/bin/env python3
"""Contributor workflow (SAYZON / Park10 guided passive capture) validated on the EXISTING F35 recordings before it is
distributed. The P-51 is not used here: it stays an independent, prospective evaluation case.

Pathway A (XN297Dump file import): the operator's two F35 XN297Dump AUTO attachments and recovery-archive members
(RECORDED, payload level). Their real capture states are not known, so step assignments below are what a contributor
would state when importing; the test checks the workflow's mechanics and that readiness is blind, not the F35 itself.
Pathway B (instrument session): a simulated guided session, whose phases map onto the same steps.
Checks: nothing is called sufficient while a required step, channel coverage, timing or integrity is missing; the next
passive captures are named for both pathways; readiness never reads protocol knowledge (the hypothesis layer is made
to fail and a misleading protocol label is given); the export carries the captures and annotations."""
import json
import os
import sys
import tempfile
import zipfile

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(H, "..", ".."))
ROOT = os.path.abspath(os.path.join(R, ".."))
sys.path[:0] = [os.path.join(R, "host", "hdcoll"), os.path.join(R, "host", "imports"), os.path.join(R, "host", "hypotheses")]
import flow  # noqa: E402
import readiness as RD  # noqa: E402
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


ATT = os.path.join(ROOT, "research", "UPSTREAM_MOD4_CENSUS", "NEWLY_RECOVERED_PRIMARY_CAPTURES", "user_own_f35_public_attachments")
tx1 = os.path.join(ATT, "1231_36495742_TX1_080092_XN297Dump_AUTO_2026-10-02.1.txt")
tx2 = os.path.join(ATT, "1231_36495741_TX2_0800B1_XN297Dump_AUTO_2026-12-16.1.txt")
zp = os.path.join(ATT, "1196_33471553_SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip")
if not all(os.path.isfile(p) for p in (tx1, tx2, zp)):
    print("SKIPPED: the F35 recordings (research tree) are not in this copy")
    raise SystemExit(0)
T = tempfile.mkdtemp(prefix="hdng_contrib_")
st = ST.Store(T)
CTL = [["throttle", "oneway"], ["steering", "centred"]]
c = st.create("F35 contributor workflow check", controls=CTL)
r0 = RD.assess(c)
check(not r0["sufficient"] and {x["status"] for x in r0["steps"]} == {"missing"} and len(r0["next"]) == 5,
      "empty collection: not sufficient, every step missing, 5 required captures named (%s)" % [n["step"] for n in r0["next"]])
check(all("XN297Dump" in n["how"]["xn297dump"] and n["how"]["instrument"] for n in r0["next"]), "each next capture says how, for both pathways")
# unlabelled imports are recordings, but not guided steps
flow.import_dump(c, tx1)
r1 = RD.assess(c)
check(not r1["sufficient"] and all(x["status"] == "missing" for x in r1["steps"]), "an import without a step statement completes no step")
# a contributor's imports, step by step (statements; the real states of these old files are unknown)
d = tempfile.mkdtemp(dir=T)
with zipfile.ZipFile(zp) as z:
    import formats  # noqa: E402
    import hashlib  # noqa: E402
    mem = sorted(n for n in z.namelist() if n.startswith("original_uploads/") and n.endswith(".txt"))
    known = {hashlib.sha256(open(x, "rb").read()).hexdigest() for x in (tx1, tx2)}
    paths = []
    for n in mem:                      # distinct recordings with packets (the archive also holds a copy of TX1)
        b_ = z.read(n)
        if hashlib.sha256(b_).hexdigest() in known:
            continue
        t_ = b_.decode("utf-8", "replace")
        pz, _ = formats.detect(t_)
        if not pz or pz.parse(t_)["quality"]["parsed"] < 100:
            continue
        p = os.path.join(d, os.path.basename(n).replace(" ", "_").replace("(", "_").replace(")", "_"))
        open(p, "wb").write(b_)
        paths.append(p)
        if len(paths) == 3:
            break
flow.import_dump(c, tx1, step="tx_alone")
flow.import_dump(c, paths[0], step="bind")
flow.import_dump(c, paths[1], step="control", control="throttle")
r2 = RD.assess(c)
S2 = {x["step"]: x for x in r2["steps"]}
check(S2["tx_alone"]["status"] == "done" and S2["bind"]["status"] == "done" and S2["control:throttle"]["status"] == "done"
      and S2["link_rest"]["status"] == "missing" and S2["control:steering"]["status"] == "missing" and not r2["sufficient"],
      "partial set: three steps done, link_rest and steering missing, not sufficient")
check([n["step"] for n in r2["next"]] == ["link_rest", "control:steering"], "next captures are exactly the missing ones (%s)" % [n["step"] for n in r2["next"]])
# misleading protocol label and a failing hypothesis layer: readiness unchanged (blind)
import hyp  # noqa: E402
orig = hyp.rank
hyp.rank = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("readiness must not read hypotheses"))
try:
    flow.import_dump(c, tx2, step="link_rest", user_labels="SGF22")
except RuntimeError:
    pass
hyp.rank = orig
flow.import_dump(c, tx2, step="link_rest", user_labels="SGF22")
flow.import_dump(c, paths[2], step="control", control="steering")
RD_hyp = RD.hyp if hasattr(RD, "hyp") else None
hyp.rank = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("readiness must not read hypotheses"))
try:
    r3 = RD.assess(c)
    blind_ok = True
except RuntimeError:
    blind_ok = False
hyp.rank = orig
check(blind_ok and RD_hyp is None, "readiness runs with the hypothesis layer disabled and imports no protocol knowledge")
S3 = {x["step"]: x for x in r3["steps"]}
chk = {x["check"]: x for x in r3["checks"]}
print("     frames per step:", {k: v["frames"] for k, v in S3.items()}, "channels:", len(chk["channels"]["value"]))
check(all(S3[k]["status"] == "done" for k in ("tx_alone", "bind", "link_rest", "control:throttle", "control:steering"))
      and chk["channels"]["ok"] and chk["timing"]["ok"] and chk["integrity"]["ok"] and r3["sufficient"],
      "every required step, channels, timing and integrity: sufficient (%s)" % r3["statement"])
# integrity failure blocks sufficiency
s0 = c.sessions()[0]
ip = os.path.join(s0.dir, "captures", "A999.lines")
open(ip, "w").write("@pkt 1 2 00 line=1\n")
r4 = RD.assess(c)
check(not r4["sufficient"] and not {x["check"]: x for x in r4["checks"]}["integrity"]["ok"], "a stray capture file makes the collection not sufficient")
os.remove(ip)
# export for remote analysis
ez = c.export()
names = zipfile.ZipFile(ez).namelist()
check(any(n.endswith("imports/annotations.json") for n in names) and any(n.endswith("imports/labels.json") for n in names)
      and any(n.endswith("SHA256SUMS.txt") for n in names), "the export carries captures, the contributor's annotations and checksums")
# contribution bundle: readiness and privacy scan inside, nothing altered, a personal path flagged rather than sent unnoticed
cb = RD.contribution(c)
zp = os.path.join(cb["folder"], cb["file"])
zi = zipfile.ZipFile(zp)
ex = json.loads(zi.read([n for n in zi.namelist() if n.endswith("/EXPORT.json")][0]))
check(cb["sufficient"] and cb["send"] == "ready to send" and ex["contribution"]["readiness"]["sufficient"]
      and ex["privacy_scan"]["findings"] == [], "contribution zip: sufficient, readiness and an empty privacy scan inside (%s)" % cb["send"])
check(zp != ez and os.path.exists(ez), "a contribution never overwrites an earlier export")
leak = os.path.join(T, "leak.txt")
open(leak, "wb").write(open(tx1, "rb").read())
if True:
    flow.import_dump(c, leak, source_note="saved from " + "C:" + "\\Users\\" + "alice\\Desktop\\p51.txt", step="switches")
    cb2 = RD.contribution(c)
    check(any(f["kind"] == "windows profile path" for f in cb2["privacy_findings"]) and cb2["send"].startswith("check the privacy"),
          "a profile path in the contributor's note is reported before sending: %s" % [f["file"] for f in cb2["privacy_findings"]])
# pathway B: a guided instrument session (simulated) maps onto the same steps
cs = st.create("instrument pathway (simulated)", controls=CTL)
s = cs.new_session("sim", {"kind": "irx4-sim", "world": "demo250k"}, {"seconds": 2.0})
RN.Runner(s, "sim", controls=[tuple(x) for x in CTL], seconds=2.0, world="demo250k", auto_operator=True).run()
rb = RD.assess(cs)
SB = {x["step"]: x for x in rb["steps"]}
print("     instrument session steps:", {k: (v["status"], v["frames"]) for k, v in SB.items()})
check(SB["tx_alone"]["frames"] > 0 and SB["link_rest"]["frames"] > 0 and SB["control:throttle"]["frames"] > 0 and SB["control:steering"]["frames"] > 0,
      "a guided instrument session fills the same steps from its phases")
# the contributor guide's step table follows the steps the application shows (no drift)
doc = open(os.path.join(os.path.dirname(os.path.dirname(H)), "docs", "contributors", "P51_EVALUATION_PROTOCOL.md"), encoding="utf-8").read()
spec = RD.steps_spec()
rows = [l.split("|")[1].strip() for l in doc.splitlines() if l.startswith("| ") and not l.startswith("| Step")]
check(rows[:len(spec["steps"])] == [x["title"] for x in spec["steps"]],
      "P51_EVALUATION_PROTOCOL.md lists the application's steps in order (%s)" % rows[:len(spec["steps"])])
check("at least %d)" % spec["sufficiency"]["min_frames_per_step"] in doc and "at least %d channels" % spec["sufficiency"]["min_channels"] in doc,
      "the guide states the application's sufficiency thresholds")
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
