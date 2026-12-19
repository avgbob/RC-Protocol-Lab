#!/usr/bin/env python3
"""The IRX4 receive-only firmware core (firmware/irx4_rx/hdrx.c), compiled for the host against register-level models
of the four radio chips (firmware/irx4_rx/sim/hdrx_sim.c). Needs a C compiler (cc/gcc). SIMULATION ONLY.

  1. safety oracle is live: two deliberately broken firmware variants are caught (model abort, guard counter)
  2. random command fuzz (valid, malformed and transmit-like lines): the chips never leave receive/idle states,
     the firmware's transmit guard never trips
  3. conformance: the Python model (host/irx4/pysim.py) and the firmware core give the same replies and the same
     captured payloads on one air timeline
  4. the instrument adapter drives the firmware core over pipes exactly as it drives the module"""
import os
import random
import shutil
import subprocess
import sys
import tempfile

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(H, "..", "..")
sys.path[:0] = [os.path.join(H, "..", "irx4"), os.path.join(R, "sim")]
import instrument as IN  # noqa: E402
import link as L  # noqa: E402
import pysim  # noqa: E402
import synthetic_tx as stx  # noqa: E402

CC = shutil.which("cc") or shutil.which("gcc")
if not CC:
    print("SKIPPED: no C compiler")
    sys.exit(0)
FW = os.path.join(R, "firmware", "irx4_rx")
T = tempfile.mkdtemp(prefix="hdrx_")
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def build(name, patch=None):
    src = open(os.path.join(FW, "hdrx.c"), encoding="utf-8").read()
    if patch:
        a, b = patch
        assert src.count(a) == 1, a
        src = src.replace(a, b)
    d = os.path.join(T, name)
    os.makedirs(os.path.join(d, "sim"))
    open(os.path.join(d, "hdrx.c"), "w", encoding="utf-8").write(src)
    shutil.copy(os.path.join(FW, "hdrx.h"), d)
    shutil.copy(os.path.join(FW, "sim", "hdrx_sim.c"), os.path.join(d, "sim"))
    exe = os.path.join(d, "hdrx_sim")
    subprocess.run([CC, "-O2", "-Wall", "-Wextra", "-Werror", "-std=c99", "-o", exe, os.path.join(d, "hdrx.c"),
                    os.path.join(d, "sim", "hdrx_sim.c")], check=True)
    return exe


def air_file(world, seconds, path):
    with open(path, "w") as f:
        for fr in world.frames_between(0, int(seconds * 1e6)):
            b = world.air_bits(fr)
            f.write("%d %d %d %d %d %s\n" % (fr[0], fr[1], world.rate_of(fr), fr[5], 8 * len(b), b.hex()))
    return path


def run(exe, air, script, speed=200):
    p = subprocess.run([exe, air], input=script.encode(), capture_output=True, env=dict(os.environ, HDRX_SIM_SPEED=str(speed)),
                       timeout=300)
    return p.returncode, [l for l in p.stdout.decode().splitlines() if not l.startswith("#tick")], p.stderr.decode()


world = stx.WORLDS["gfsk250k"]()
air = air_file(world, 60, os.path.join(T, "air.txt"))
exe = build("good")

# ---------------------------------------------------------------- 1. the oracle catches a transmitter
bad1 = build("bad_config", ("wr(NRF, 0x00, 0x03);", "hal_cs(NRF, 0); hal_spi(0x20); hal_spi(0x02); hal_cs(NRF, 1);"))
rc, out, err = run(bad1, air, "chip nrf24\npreset nrf1m\nch 40\nsync 710f55\nrxraw 16 80\n")
check(rc == 3 and "!TX nrf24" in err, "variant writing CONFIG=PWR_UP without PRIM_RX directly: model aborts (%d, %s)" % (rc, err.strip()[:60]))
bad2 = build("bad_guarded", ("wr(NRF, 0x00, 0x03);", "wr(NRF, 0x00, 0x02);"))
rc, out, err = run(bad2, air, "chip nrf24\npreset nrf1m\nch 40\nsync 710f55\nrxraw 16 80\nstop\n")
check(rc == 4 and "guard=" in err and "guard=0" not in err, "same write through the firmware's guard: refused and counted (%d, %s)" % (rc, err.strip()))
bad3 = build("bad_strobe", ("strobe(CC, 0x3A); strobe(CC, 0x34);\n\thal_delay_us(900);\n\tcc_insync = 0;",
                            "hal_cs(CC, 0); hal_spi(0x35); hal_cs(CC, 1);\n\tcc_insync = 0;"))
rc, out, err = run(bad3, air, "chip cc2500\npreset nrf250k\nch 38\nsync none\nrxraw 16 80\n")
check(rc == 3 and "cc2500" in err, "variant strobing CC2500 STX: model aborts (%d)" % rc)
bad4 = build("bad_a7105", ("strobe(A71, 0xC0);\n\thal_delay_us(300);\n\treturn 0;", "hal_cs(A71, 0); hal_spi(0xD0); hal_cs(A71, 1);\n\treturn 0;"))
rc, out, err = run(bad4, air, "chip a7105\nphy 500000\nch 38\nsync 12345678\nrxraw 16 80\n")
check(rc == 3 and "a7105" in err, "variant strobing A7105 TX: model aborts (%d)" % rc)

# ---------------------------------------------------------------- 2. fuzz
rnd = random.Random(20261219)
VERBS = ["info", "stop", "chip", "preset", "phy", "ch", "chplan", "sync", "rxraw", "rssiscan", "rssitrace", "tx", "txraw",
         "txp", "pwr", "poke", "bind", "START", "xn", "ack", "fhtx", "", "@raw", "#"]
ARGS = ["nrf24", "cc2500", "a7105", "cyrf6936", "nrf250k", "nrf1m", "nrf2m", "none", "e7e7e7e7", "aaaa", "710f55", "e7e7e7e7e7",
        "aa", "0", "1", "3", "16", "32", "52", "61", "64", "83", "98", "125", "200", "250000", "500000", "1000000", "2000000",
        "31250", "70", "75", "20", "-5", "99999999999", "zz", "2400000000", "TX", "tx"]
N = 4000
script = "".join((rnd.choice(VERBS) + "".join(" " + rnd.choice(ARGS) for _ in range(rnd.randint(0, 5))) + "\n")
                 for _ in range(N))
TIMED = ["chip cc2500\npreset nrf250k\nch 38\nsync none\nrxraw 30 80\n", "stop\nchip nrf24\nsync 9b3c5e21\nrxraw 14 80\n",
         "stop\nchip cc2500\nrssiscan 30 40 20 70\n", "chip a7105\nphy 250000\nrssiscan 36 40 20 90\n", "chip cyrf6936\nrssiscan 36 40 20 90\n"]
import time  # noqa: E402
p = subprocess.Popen([exe, air], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     env=dict(os.environ, HDRX_SIM_SPEED="100"))
for blk in TIMED:            # receive paths first, while the air timeline is still running
    p.stdin.write(blk.encode())
    p.stdin.flush()
    time.sleep(0.08)
o, e = p.communicate((script + "stop\ninfo\n").encode(), timeout=300)
rc, out, err = p.returncode, [l for l in o.decode().splitlines() if not l.startswith("#tick")], e.decode()
check(rc == 0 and "!TX" not in err and "guard=0" in err, "fuzz of %d command lines: no transmit state, guard counter 0 (exit %d)" % (N, rc))
ok_n = sum(l.startswith("@ok") for l in out)
er_n = sum(l.startswith("@err") for l in out)
check(ok_n > 300 and er_n > 300, "fuzz exercised accepted (%d) and refused (%d) commands" % (ok_n, er_n))
check(any(l.startswith("@ok hdng-rx=1") and "tx=never" in l and " guard=0 " in l for l in out[-3:]), "firmware still answers 'tx=never guard=0' after the fuzz")
nrx = sum(l.startswith("@raw") or l.startswith("@rssi") for l in out)
check(nrx > 50, "fuzz session produced %d capture and survey lines (receive paths were reached)" % nrx)

# ---------------------------------------------------------------- 3. conformance of the Python model
SCRIPT = ["info", "chip cc2500", "preset nrf250k", "ch 38", "sync 9b3c5e21", "rxraw 14 80", "chip nrf24", "sync aa",
          "phy 123456", "rxraw 8 80", "sync 9b3c5e21", "rxraw 33 80", "preset nrf2m", "chip cc2500", "rssiscan 0 3 10 70",
          "chip cyrf6936", "rxraw 8 80", "chip a7105", "preset nrf250k", "sync aaaa", "rxraw 8 80", "ch 99", "rssiscan 80 90 10 70",
          "tx 1", "chip sx1276", "rssiscan 5 2 10 70", "sync 123", "ch 200"]
py = pysim.PySim(world)
py_out = []


def py_reply(line):
    py.write((line + "\n").encode())
    while True:
        l = py.readline(0)
        if l and (l.startswith("@ok") or l.startswith("@err")):
            py.write(b"stop\n")
            while py.out:
                py.out.popleft()
            py.mode = None
            return l


IDENT = ("fw=", "sim=", "model=", "models-fw=", "device=", "dev=irx4")


def norm(l):   # counters, the clock and the identity fields differ by design; everything else must be identical
    return " ".join(x for x in l.split() if not x.startswith(("raw=", "drop=", "ovf=", "t0=", "mode=") + IDENT))


rc, c_out, err = run(exe, air, "".join(s + "\nstop\n" for s in SCRIPT))
c_rep = [norm(l) for l in c_out if (l.startswith("@ok") or l.startswith("@err")) and not l.startswith("@ok stop")]
p_rep = [norm(py_reply(s)) for s in SCRIPT]
diff = [(s, a, b) for s, a, b in zip(SCRIPT, c_rep, p_rep) if a != b]
for d in diff[:5]:
    print("   differ: %r\n      firmware: %s\n      python:   %s" % d)
check(len(c_rep) == len(SCRIPT) and not diff, "Python model and firmware core give the same reply to %d commands (identity fields aside)" % len(SCRIPT))
# identity: the firmware reports its version; the model reports fw=none and names the firmware source it models
c_info = next(l for l in c_out if l.startswith("@ok hdng-rx=1"))
p_info = py_reply("info")
fwv = dict(x.split("=", 1) for x in c_info.split() if "=" in x).get("fw")
pk = dict(x.split("=", 1) for x in p_info.split() if "=" in x)
check(pk.get("fw") == "none" and pk.get("sim") == "hdrx-pysim" and pk.get("models-fw") == fwv,
      "the model says fw=none and models firmware source %s, the version the firmware core reports (%s)" % (pk.get("models-fw"), fwv))

SYNCB = "10011011001111000101111000100001"
TRUE = set()
for fr in world.frames_between(0, 30_000_000):
    bb = "".join("%8s" % bin(x)[2:] for x in world.air_bits(fr)).replace(" ", "0")
    TRUE.add(bb[bb.find(SYNCB) + 32:][:104])
for chip, setup, rate in [("cc2500 chip-sync", ["chip cc2500", "preset nrf250k", "ch 38", "sync 9b3c5e21", "rxraw 14 80"], 250000),
                          ("cc2500 carrier-sense", ["chip cc2500", "preset nrf250k", "ch 38", "sync none", "rxraw 30 80"], 250000),
                          ("nrf24 address", ["chip nrf24", "preset nrf250k", "ch 38", "sync 9b3c5e21", "rxraw 14 80"], 250000)]:
    lk = L.Link(L.ProcTransport(exe, air, speed=40))
    for s in setup:
        lk.cmd(s)
    c_raw = [l.split()[3] for l in lk.events(5.0) if l.startswith("@raw")]
    lk.close()
    w2 = stx.WORLDS["gfsk250k"]()
    lk = L.Link(pysim.PySim(w2))
    for s in setup:
        lk.cmd(s)
    p_raw = [l.split()[3] for l in lk.events(5.0) if l.startswith("@raw")]
    # every capture of either implementation must be a frame the world really sent (bits after the sync word)
    al = lambda h: (lambda b: b[b.find(SYNCB) + 32:][:104] if SYNCB in b else None)(bin(int(h, 16))[2:].zfill(4 * len(h)))  # noqa: E731
    if "carrier" in chip:
        cs, ps = {al(x) for x in c_raw}, {al(x) for x in p_raw}
    else:
        cs, ps = {bin(int(x, 16))[2:].zfill(112)[:104] for x in c_raw}, {bin(int(x, 16))[2:].zfill(112)[:104] for x in p_raw}
    check(len(c_raw) >= 20 and len(p_raw) >= 20 and cs <= TRUE and ps <= TRUE and len(cs & ps) >= 5,
          "%s: firmware core and Python model capture only frames the world sent (%d / %d captures, %d common)" % (
              chip, len(c_raw), len(p_raw), len(cs & ps)))

# ---------------------------------------------------------------- 4. the adapter on the firmware core
tr = L.ProcTransport(exe, air, speed=40)
inst = IN.Irx4Instrument(L.Link(tr))
r = inst.acquire({"kind": "rxraw", "rate": 250_000, "ch": 38, "sync": "aa", "alt": "55", "len": 32, "min_dbm": -75, "seconds": 3})
check(r["outcome"] == "completed" and len(r["lines"]) > 10, "adapter + firmware core: preamble capture via carrier-sense (%d captures, %s)" % (len(r["lines"]), r.get("note")))
offs = [bin(int(l.split()[3], 16))[2:].zfill(256).find(SYNCB) for l in r["lines"]]
check(all(0 <= o <= 40 for o in offs) and len(set(offs)) <= 4, "host correlator: the transmitter's sync word follows within 40 bits in every capture (offsets %s)" % sorted(set(offs)))
r = inst.acquire({"kind": "rssiscan", "rate": 1_000_000, "first": 30, "last": 46, "ms": 120, "min_dbm": -70})
lv = {int(l.split()[1]): int(l.split("max=")[1].split()[0]) for l in r["lines"] if l.startswith("@rssi")}
check(r["outcome"] == "completed" and max(lv, key=lv.get) in world.truth["channels"], "adapter + firmware core: survey peak on a true channel (%s)" % max(lv, key=lv.get))
r = inst.acquire({"kind": "rxraw", "rate": 2_000_000, "ch": 38, "sync": "aa", "alt": "55", "len": 32, "min_dbm": -75, "seconds": 1})
check(r["outcome"] == "refused", "adapter + firmware core: 2 Mbit/s preamble capture refused")
inst.l.close()
check(tr.returncode == 0 and "guard=0" in tr.stderr and "!TX" not in tr.stderr, "firmware core exits clean after the adapter session (guard 0)")
shutil.rmtree(T, ignore_errors=True)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
