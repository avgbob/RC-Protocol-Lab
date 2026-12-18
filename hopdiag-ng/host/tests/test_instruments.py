#!/usr/bin/env python3
"""Offline tests of the instrument layer (no hardware). Run: python3 host/tests/test_instruments.py [ORACLE_BIN]
ORACLE_BIN: the V13 oracle (sgf22_host built with -DV13 on the production source), for the identity cross-check."""
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "instruments"))
import clockmap as cm  # noqa: E402
import f35_observe as fo  # noqa: E402
import mpmv2_bench_adapter as ad  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    print(("ok   " if cond else "FAIL ") + what)
    fails += not cond


# --- transmit guard: passive commands pass, transmitting ones refused, unknown refused (fails closed)
for c in ["info", "xn 1 1 0 0 1", "xaddr c7953cbba5", "ch 28", "rx 9", "rx 9 fixed", "rxraw 40 70", "rssiscan 0 83",
          "rssitrace 1000 70", "stop", "chip cc2652"]:
    try:
        ad.check_command(c, False); ok = True
    except ad.GuardError:
        ok = False
    check(ok, "guard allows passive '%s'" % c)
for c in ["tx 0102", "txp 4000 0 01", "timing", "ack 1", "fasst 10", "pwr 0x7217", "txraw 00", "txrxraw 4 500 00"]:
    try:
        ad.check_command(c, False); ok = False
    except ad.GuardError:
        ok = True
    check(ok, "guard refuses transmit '%s' when passive" % c)
for c in ["peek 0x40045000", "poke 1 2", "ovr 1", "hang", "sched 1000", "frobnicate", "chip sx1281"]:
    for active in (False, True):
        try:
            ad.check_command(c, active); ok = False
        except ad.GuardError:
            ok = True
        check(ok, "guard refuses '%s' (active=%s)" % (c, active))
check(ad.check_command("txp 4000 10 01", True) == "txp", "guard allows txp in an authorised active run")

# --- line parsing, unwrap, reset
u = ad.Unwrapper()
e = ad.parse_line("@rx 4294967000 28 a0090b81002f006a crc=ok rssi=-41 foff=12", u, 1)
check(e.kind == "rx" and e.fields["ch"] == 28 and e.fields["hex"] == "a0090b81002f006a" and e.fields["crc"] == "ok",
      "parse @rx")
e2 = ad.parse_line("@rx 500 28 crc=ok rssi=-40", u, 2)
check(e2.device_us == (1 << 32) + 500 and e2.fields["hex"] == "", "unwrap across 32-bit wrap, empty payload (ack)")
r = ad.parse_line("# mpm-v2 bench ready reset=system", u, 3)
check(r.kind == "reset" and r.fields["reason"] == "system" and u.last is None, "reset marker resets the time base")

# --- F35 observation plan vs the S1.0 identity map (RX 50..53) and the production rule
for ident, order in [((0x2F, 0x00, 0x6A), [21, 68, 52, 36])]:
    addr, hops = fo.flight_from_identity(*ident)
    check(hops == order and addr[:4] == bytes([0x55, 0x2F, 0, 0x6A]), "RX 50 identity -> DESC 21-68-52-36")
plan = fo.flight_setups(bytes.fromhex("a0090b81002f006a"))
check(plan["hops"] == [21, 68, 52, 36] and all(s[0] == "xn 1 1 0 0 1" for s in plan["setups"].values()),
      "flight plan from an A0 payload")
for s in fo.bind_setup() + [l for v in plan["setups"].values() for l in v]:
    ad.check_command(s, False)
check(True, "every generated setup line passes the passive guard")

oracle = sys.argv[1] if len(sys.argv) > 1 else None
if oracle and os.path.exists(oracle):
    rnd = random.Random(20261218)
    bad = 0
    for _ in range(3000):
        a, b, c = rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)
        out = subprocess.run([oracle, "ident", "%x" % a, "%x" % b, "%x" % c], capture_output=True, text=True).stdout
        bad += [int(x) for x in out.split()] != fo.flight_from_identity(a, b, c)[1]
    check(bad == 0, "f35_observe hops == production F35_set_hops() on 3000 random identities (oracle)")
else:
    print("skip oracle cross-check (no oracle binary given)")

# --- f35_key: every packet counter recoverable from byte 0 + channel
hops = [21, 68, 52, 36]
okk = True
for pc in range(120):
    p0 = ((pc >> 1) & 0x3C) | (pc & 1) | 0x80
    okk &= cm.f35_key(bytes([p0]) + bytes(8), hops[(pc >> 1) & 3], hops) == pc
check(okk, "f35_key recovers pc 0..119 from byte 0 and the hop channel")

# --- clock map on synthetic data: 23.5 ppm, offset, jitter, 3 outliers, ambiguity resolved by host time
rnd = random.Random(7)
A, B = [], []
for k in range(2000):
    pc = k % 120
    ta = 1_000_000 + k * 3970
    hn = ta * 1000 + rnd.randint(-2_000_000, 2_000_000)           # host time: +-2 ms USB jitter
    A.append((pc, ta, hn))
    if pc % 8 in (0, 1):                                            # dongle on one channel: 2 of 8 packets
        tb = 5_000_000 + ta * (1 + 23.5e-6) + 311 + rnd.gauss(0, 1.5)
        if k in (400, 401, 1200):
            tb += 900                                               # three wrong timestamps
        B.append((pc, tb, hn + rnd.randint(-2_000_000, 2_000_000)))
pairs, unmatched = cm.match(A, B, window_ns=100_000_000)
m = cm.fit(pairs)
check(unmatched == 0 and len(pairs) == len(B), "match: all dongle packets paired (counter + host window)")
check(abs(m.rate * 1e6 - 23.5) < 0.2 and m.n_rejected == 3 and m.rms_us < 2.5,
      "fit: rate %.2f ppm, %d rejected, rms %.2f us" % (m.rate * 1e6, m.n_rejected, m.rms_us))
print(m.summary())

print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
