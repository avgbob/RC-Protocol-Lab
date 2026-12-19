#!/usr/bin/env python3
"""IRX4 link: receive-only command allowlist, identity check and outcome classes. No hardware, no compiler."""
import os
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, "..", "irx4"), os.path.join(H, "..", "passive"), os.path.join(H, "..", "..", "sim")]
import instrument as IN  # noqa: E402
import link as L  # noqa: E402
import pysim  # noqa: E402
import synthetic_tx as stx  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


# ---------------------------------------------------------------- allowlist
GOOD = ["info", "stop", "chip cc2500", "chip nrf24", "preset nrf250k", "phy 250000", "phy 125000 62500 232000", "ch 52",
        "chplan 2400000000 1000000", "sync e7e7e7e7", "sync none", "sync 710f55", "rxraw 32 75", "rssiscan 0 83 150 70",
        "rssitrace 3000 70 30"]
# every transmitting or memory verb of the mpm-v2 bench and of HOPDIAG 3.4.1, plus malformed lines
BAD = ["tx 1", "txp 10", "txraw aabb", "txrxraw aa", "timing 1", "fasst", "fasstest", "sfhss", "tfhss", "fhtx", "ack 1",
       "pwr 7", "peek 0", "poke 0 1", "ovr 1", "hang", "sched 1", "START", "BIND 3", "INIT", "SET mode LIVE",
       "MOTORS_DISCONNECTED CONFIRMED", "xn 1 1 0 0 1", "xaddr c7953cbba5", "nrf 1", "esb 1", "rx", "rx 32",
       "info; tx 1", "stop\ntx 1", "chip cc2500 tx", "sync e7e7e7e7 cfcfcfcf", "rxraw 32 75 tx", "ch 52\rtx", "",
       " info", "INFO", "chip sx1276", "preset nrf2mble", "rxraw 100 75", "sync zz", "bind", "reset", "dfu", "reboot"]
for g in GOOD:
    try:
        L.check_command(g)
        check(True, "allowed: %r" % g)
    except L.CommandRejected:
        check(False, "allowed: %r" % g)
for b in BAD:
    try:
        L.check_command(b)
        check(False, "rejected: %r" % b)
    except L.CommandRejected:
        check(True, "rejected: %r" % b)


class Recorder:
    """a transport that records what reaches it and answers like some other device"""
    virtual = True

    def __init__(self, answer):
        self.sent, self.answer, self.q = [], answer, []

    def write(self, b):
        self.sent.append(b)
        a = self.answer(b.decode().strip())
        if a:
            self.q.append(a)

    def readline(self, timeout):
        return self.q.pop(0) if self.q else None

    def close(self):
        pass


# nothing rejected by the allowlist reaches the transport
rec = Recorder(lambda l: "@ok")
lk = L.Link(rec)
for b in BAD:
    try:
        lk.cmd(b, timeout=0.2)
    except L.CommandRejected:
        pass
check(rec.sent == [], "no rejected line reached the transport (%d attempts)" % len(BAD))

# ---------------------------------------------------------------- identity: only the receive-only firmware is accepted
for name, ans in [
    ("mpm-v2 bench", lambda l: "@ok bench=1 sniffer=13 dev=cc2652p" if l == "info" else "@ok"),
    ("firmware reporting tx=maybe", lambda l: "@ok hdng-rx=1 tx=maybe guard=0" if l == "info" else "@ok"),
    ("tripped transmit guard", lambda l: "@ok hdng-rx=1 tx=never guard=2 chips=nrf24:1" if l == "info" else "@ok"),
]:
    try:
        IN.Irx4Instrument(L.Link(Recorder(ans)))
        check(False, "refused: " + name)
    except L.NotReceiveOnly:
        check(True, "refused: " + name)
try:
    lk2 = L.Link(Recorder(lambda l: None))
    lk2.cmd("info", timeout=0.3)
    check(False, "silent port -> NoResponse")
except L.NoResponse:
    check(True, "silent port -> NoResponse")

# ---------------------------------------------------------------- outcome classes stay distinct
world = stx.WORLDS["gfsk250k"]()
inst = IN.Irx4Instrument(L.Link(pysim.PySim(world)))
check(inst.identity["tx"] == "never" and inst.identity["hdng-rx"] == "1", "simulated module identifies as receive-only")
r = inst.acquire({"kind": "rxraw", "rate": 1_000_000, "ch": 40, "sync": "aa", "alt": "55", "len": 32, "min_dbm": -75, "seconds": 1})
check(r["outcome"] == "refused" and "instrument limit" in r["note"], "1 Mbit/s preamble capture: refused as an instrument limit, not 'nothing on air'")
r = inst.acquire({"kind": "rxraw", "rate": 250_000, "ch": 38, "sync": "aa", "alt": "55", "len": 64, "min_dbm": -75, "seconds": 1})
check(r["outcome"] == "refused" and "61 bytes" in r["note"], "64-byte capture: refused as an instrument limit")
r = inst.acquire({"kind": "rxraw", "rate": 250_000, "ch": 3, "sync": "aa", "alt": "55", "len": 32, "min_dbm": -75, "seconds": 1})
check(r["outcome"] == "completed" and r["lines"] == [], "quiet channel: completed with no captures (no sync), not refused")
r = inst.acquire({"kind": "rxraw", "rate": 250_000, "ch": 38, "sync": "aa", "alt": "55", "len": 32, "min_dbm": -75, "seconds": 1})
check(r["outcome"] == "completed" and len(r["lines"]) > 3 and r["path"] == "carrier-sense+host-sync", "active channel: frames through carrier-sense + host correlator (%d)" % len(r["lines"]))
r = inst.acquire({"kind": "rssiscan", "rate": 1_000_000, "first": 0, "last": 83, "ms": 50, "min_dbm": -70})
check(r["outcome"] == "completed" and sum(l.startswith("@rssi") for l in r["lines"]) == 84, "energy survey 0..83 completed on the CC2500")
inst2 = IN.Irx4Instrument(L.Link(pysim.PySim(world, present=("nrf24",))))
r = inst2.acquire({"kind": "rxraw", "rate": 125_000, "ch": 38, "sync": "aa", "alt": "55", "len": 32, "min_dbm": -75, "seconds": 1})
check(r["outcome"] == "refused", "CC2500 absent: 125 kbit/s refused (no chip for it)")
r = inst2.acquire({"kind": "rssiscan", "rate": 1_000_000, "first": 0, "last": 83, "ms": 50, "min_dbm": -70})
check(r["outcome"] == "completed" and "above/below" in (r["note"] or ""), "CC2500 absent: survey falls back to the nRF24L01 with its limit stated")


class Dead(pysim.PySim):
    def readline(self, timeout):
        return None if getattr(self, "dead", False) else super().readline(timeout)


d = Dead(world)
inst3 = IN.Irx4Instrument(L.Link(d))
d.dead = True
r = inst3.acquire({"kind": "rxraw", "rate": 250_000, "ch": 38, "sync": "aaaa", "len": 16, "min_dbm": -75, "seconds": 1})
check(r["outcome"] == "no_response", "module unplugged during a run: no_response (got %s)" % r["outcome"])
sent = [s.split()[0] for i in (inst, inst2, inst3) for s in i.l.sent]
check(set(sent) <= set(L.ALLOWED), "every line sent in this test is on the allowlist (%d lines)" % len(sent))
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
