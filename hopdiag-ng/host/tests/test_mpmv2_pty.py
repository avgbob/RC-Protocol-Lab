#!/usr/bin/env python3
"""The adapter over mpm-v2's own unmodified tools/bench/mpm_bench.py, against a pseudo-terminal that plays a bench
(scripted lines in the documented line protocol; not a radio). Checks: info version gate, passive setup, events with
host timestamps, a watchdog reset re-applies the setup and logs a gap, a transmit command never reaches the device.
  MPMV2_DIR=<pinned checkout> python3 host/tests/test_mpmv2_pty.py"""
import io
import json
import os
import pty
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.environ["MPMV2_DIR"], "lib", "pyserial"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "instruments"))
import mpmv2_bench_adapter as ad  # noqa: E402

master, slave = pty.openpty()
received = []


import select
unplug = threading.Event()


def device():
    buf = b""
    sent_reset = False
    while not unplug.is_set():
        if not select.select([master], [], [], 0.05)[0]:
            continue
        try:
            buf += os.read(master, 256)
        except OSError:
            return
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            l = line.decode().strip()
            received.append(l)
            if l == "info":
                os.write(master, b"@ok bench=1 sniffer=13 dev=cc2652p phy=nrf1m framing=xn297\r\n")
            elif l.startswith("rx"):
                os.write(master, b"@ok rx len=9 sync=0f55xxxx syncthr=0x1f var=2\r\n")
                os.write(master, b"@rx 1000 28 a0090b81002f006a crc=ok rssi=-38 foff=4\r\n")
                os.write(master, b"@rx 1190 28 crc=ok rssi=-52 foff=-2\r\n")
                if not sent_reset:
                    sent_reset = True
                    os.write(master, b"# mpm-v2 bench ready reset=system\r\n")
            elif l == "stop":
                os.write(master, b"@ok stop tx=0 rx=2 err=0 ok=2 nok=0 buf_full=0\r\n")
            else:
                os.write(master, b"@ok\r\n")


threading.Thread(target=device, daemon=True).start()
transcript = io.StringIO()
bench = ad.open_bench(os.ttyname(slave), transcript)
log = io.StringIO()
inst = ad.Mpmv2Bench(bench, "dongle1", os.path.join(os.path.dirname(__file__), "..", "instruments", "caps",
                                                    "mpmv2-bench-zbdongle-p.json"), log)
fails = 0
info = inst.identify()
fails += info["dev"] != "cc2652p"
inst.configure(["xn 1 1 0 0 1", "xaddr c7953cbba5", "ch 28", "rx 9"])
evs = list(inst.events(1.0))
kinds = [e.kind for e in evs]
print("events:", kinds)
fails += kinds[:4] != ["rx", "rx", "reset", "gap"]
fails += evs[0].fields["hex"] != "a0090b81002f006a" or evs[1].fields["hex"] != ""
fails += any(e.host_ns <= 0 for e in evs)
try:
    inst.cmd("txp 4000 0 a0")
    fails += 1
except ad.GuardError as e:
    print("refused:", e)
time.sleep(0.2)
fails += any(r.startswith("tx") for r in received)
fails += received.count("xaddr c7953cbba5") != 2          # setup re-applied once after the reset
print("device received:", received)
# capture window with validity (the device answers the 2nd rx without a reset)
w, evs2 = ad.capture(inst, ad.xn297_setup("c7953cbba5", 28, enhanced=True, max_len=9), 0.8,
                     {"address": "supplied by the operator", "channel": "supplied"})
v = w.validity()
print("validity:", v["valid"], v["problems"], w.counts, w.stop_counters)
fails += not (v["valid"] and w.counts["crc_ok"] == 2 and w.stop_counters.get("tx") == "0")
tr = transcript.getvalue().splitlines()
fails += not (any(" > rx 9" in l for l in tr) and any(" < @rx 1000 28 a0090b81002f006a" in l for l in tr))
print("transcript lines:", len(tr))
# disconnect: the port disappears
unplug.set(); time.sleep(0.2)
os.close(master)
time.sleep(0.5)
evs3 = list(inst.events(1.5))
print("after close:", [e.kind for e in evs3])
fails += not any(e.kind == "disconnect" for e in evs3)
print("log lines:", len(log.getvalue().splitlines()), "first:", json.loads(log.getvalue().splitlines()[0])["kind"])
try:
    bench.close()
except Exception:
    pass
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
