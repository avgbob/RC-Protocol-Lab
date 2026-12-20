#!/usr/bin/env python3
"""Protocol-family models as testable predictions (host/hypotheses/family_models.py), receive-only:
  1. the model reproduces the source: the hop table equals the one in the research copy of the MULTI SGF22 source;
  2. historical XN297Dump AUTO captures of two F-35 transmitters (research/UPSTREAM_MOD4_CENSUS): from the bind payload
     alone the model predicts the operational address and the channels AUTO kept; identities 08 00 92 and 08 00 B1
     fall in different table rows, so this is not one memorised answer;
  3. physical fixtures: the P051 bind payload predicts the identity measured there; S03's measured channels confirm it
     by the engine's rule (>= half of the predicted channels with >= 3 control frames per dwell);
  4. an address that fails the model's CRC8 gives no prediction;
  5. simulated sessions (generic XN297 aircraft whose address happens to satisfy the model): channels that follow the
     model are confirmed and the full inventory is skipped; channels that do not follow it leave the prediction
     unconfirmed and the full inventory runs (general discovery)."""
import os
import re
import sys
import tempfile
import threading

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ROOT = os.path.join(H, "..")
RES = os.path.join(ROOT, "..", "research")
for d in ("hdcoll", "passive", "irx4", "instruments", "imports", "hypotheses"):
    sys.path.insert(0, os.path.join(H, d))
sys.path[:0] = [os.path.join(ROOT, "sim"), os.path.join(ROOT, "tools")]
import family_models as FM  # noqa: E402

fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    fails += not ok


# 1. the table from the source
src = os.path.join(RES, "F35_TIMING_CALIBRATION_20261217", "source", "readable", "SGF22_nrf24l01_f35cal4_r6_e94493f.ino")
if os.path.isfile(src):
    t = open(src, encoding="utf-8", errors="replace").read()
    body = t[t.index("static void __attribute__((unused)) SGF22_set_hops"):]
    rows = re.findall(r"\{ *(0x[0-9A-Fa-f]{2}), *(0x[0-9A-Fa-f]{2}), *(0x[0-9A-Fa-f]{2}), *(0x[0-9A-Fa-f]{2}) *\}", body)[:5]
    check([tuple(int(x, 16) for x in r) for r in rows] == list(FM.SGF22_HOP), "hop table equals the source's SGF22_set_hops table")
else:
    print("SKIP source table check (research folder not present)")

# 2. historical XN297Dump AUTO captures
dumps = os.path.join(RES, "UPSTREAM_MOD4_CENSUS", "NEWLY_RECOVERED_PRIMARY_CAPTURES", "user_own_f35_public_attachments")
seen_rows = set()
for name in ("1231_36495742_TX1_080092_XN297Dump_AUTO_2026-10-02.1.txt", "1231_36495741_TX2_0800B1_XN297Dump_AUTO_2026-12-16.1.txt"):
    p = os.path.join(dumps, name)
    if not os.path.isfile(p):
        print("SKIP %s (not present)" % name)
        continue
    t = open(p, encoding="utf-8", errors="replace").read()
    binds = [bytes.fromhex(m.replace(" ", "")) for m in re.findall(r"A= C7 95 3C BB A5 P\(8\)= ([0-9A-F ]{23})", t)]
    ops = re.findall(r"A= (55 [0-9A-F]{2} [0-9A-F]{2} [0-9A-F]{2} [0-9A-F]{2}) P\(9\)", t)
    kept = [sorted(int(x.strip("*")) for x in k.split()) for k in re.findall(r"Keeping only RF channels with more than \d+ packets: ([0-9* ]+)", t)]
    op_addr = ops[0].replace(" ", "").lower() if ops else None
    op_kept = kept[-1] if kept else None
    if binds:
        pr = FM.predict([binds[0]])[0]
        seen_rows.add(pr["row"])
        check(pr["operational_address"] == op_addr, "%s: bind payload %s -> address %s (AUTO saw %s)" % (name[:30], binds[0].hex(), pr["operational_address"], op_addr))
        check(sorted(pr["channels"]) == op_kept, "%s: predicted channels %s = AUTO's kept channels %s" % (name[:30], sorted(pr["channels"]), op_kept))
    elif op_addr:
        pr = FM.predict(address=op_addr)[0]
        seen_rows.add(pr["row"])
        check(sorted(pr["channels"]) == op_kept, "%s: address %s -> channels %s = AUTO's kept %s" % (name[:30], op_addr, sorted(pr["channels"]), op_kept))
check(len(seen_rows) == 2, "the two transmitters fall in different table rows: %s" % sorted(seen_rows))

# 3. physical fixtures
import reanalyse_xn297_session as R  # noqa: E402
F = os.path.join(ROOT, "tests", "fixtures", "c1_hw_20261219")
caps = R.load_captures(os.path.join(F, "P051-20261220-053251"))
bind = next(bytes.fromhex(l.split()[3]) for c in caps if c["id"] == "A048" for l in c["lines"] if l.startswith("@raw"))
b_pl = next(f["payload"] for c in caps if c["id"] == "A048" for f in R.frames(c["lines"]) if f["addr"] == "c7953cbba5")
pr = FM.predict([b_pl])[0]
check(pr["operational_address"] == "550800b1fd", "P051 bind payload %s -> address %s, measured 550800b1fd" % (b_pl.hex(), pr["operational_address"]))
s03 = R.analyse(os.path.join(F, "S03-20261220-021920"), "550800b1fd")
per = {c: s03["channels"].get(str(c), {}).get("op_per_s") or 0 for c in pr["channels"]}
check(sum(1 for v in per.values() if v >= 3) * 2 >= len(per), "S03 measurements confirm the prediction (control frames/s per predicted channel: %s)" % per)
check(pr["traversal_order_hypothesis"]["status"].startswith("less certain"), "traversal order kept apart as a hypothesis")

# 4. no prediction for an address the model's check rejects
check(FM.predict(address="550800b1fe") == [] and FM.predict(address="d7db3421bb") == [], "CRC8 / structure mismatch: no prediction")

# 5. simulated sessions
import demo_worlds as DW  # noqa: E402
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

CTL = (("throttle", "oneway"), ("elevator", "centred"))
IDENT = bytes([0x3A, 0x00, 0x51])        # an arbitrary identity (not from any real transmitter)


class FamilyWorld(DW.Xn297World):
    def __init__(self, follows):
        super().__init__(name="xn297_family", seed=47)
        DW.DemoWorld.__init__(self, name="xn297_family", rate=1_000_000, seed=47, hop=4, period_us=4000, controls=CTL)
        a = bytes([0x55]) + IDENT
        self.addr = a + bytes([FM._crc8(a)])
        pred = FM.predict(address=self.addr.hex())[0]["channels"]
        self.hops = list(pred) if follows else [c + 7 for c in pred]
        self.truth = {"family": "xn297", "address": self.addr.hex(), "link_channels": sorted(self.hops)}


prof = RN.load_profile("sayzon_aircraft")
for follows in (True, False):
    w = "xn297_family_%s" % follows
    DW.WORLDS[w] = (lambda f=follows: FamilyWorld(f))
    st = ST.Store(tempfile.mkdtemp())
    c = st.create(w, controls=[list(x) for x in CTL])
    s = c.new_session("sim", {"kind": "irx4-sim", "world": w}, {"seconds": 2.0, "profile": "sayzon_aircraft"})
    r = RN.Runner(s, "sim", controls=list(CTL), seconds=2.0, world=w, autonomous=False, budget=900, profile=prof)
    r._op_hook = lambda phase, prompt, controls, r=r: threading.Timer(0.05, lambda: r.answer("done")).start()
    r.run()
    Fd = {f["id"]: f for f in r.engine.findings}
    fm = Fd.get("family_model", {})
    inv = "hop_inventory" in Fd
    used = sorted({a["request"]["ch"] for a in r.engine.acq if a["question"] == "Q9 fields"})
    hops = FamilyWorld(follows).hops
    if follows:
        check(r.status == "finished" and fm.get("label") == "MEASURED" and not inv and set(used) <= set(hops),
              "model followed: prediction confirmed (%s), no full inventory, guided steps on %s" % (fm.get("statement", "")[:90], used))
    else:
        check(r.status == "finished" and fm.get("label") == "UNRESOLVED" and inv and used and set(used) <= set(hops),
              "model not followed: not confirmed (%s), full inventory ran, guided steps on %s (link %s)" % (fm.get("statement", "")[:90], used, sorted(hops)))
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
