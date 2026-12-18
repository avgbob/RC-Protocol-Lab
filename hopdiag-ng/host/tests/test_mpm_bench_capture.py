#!/usr/bin/env python3
"""mpm_bench_capture.py against a pseudo-terminal playing a bench (scripted line protocol; no radio):
terminal output unchanged, every line in the file with time stamps, markers saved and never sent, Ctrl+C (SIGINT)
loses nothing already received, an existing file is never overwritten.
  MPMV2_DIR=<pinned checkout> python3 host/tests/test_mpm_bench_capture.py"""
import os
import pty
import select
import signal
import subprocess
import sys
import tempfile
import threading
import time

TOOL = os.path.join(os.path.dirname(__file__), "..", "mpmv2_tools", "mpm_bench_capture.py")
fails = 0


def check(c, w):
    global fails
    print(("ok   " if c else "FAIL ") + w)
    fails += not c


def run_session(logpath, stdin_lines, interrupt_after=None, stream=40):
    master, slave = pty.openpty()
    got, stop = [], threading.Event()

    def device():
        buf = b""
        while not stop.is_set():
            if not select.select([master], [], [], 0.05)[0]:
                continue
            try:
                buf += os.read(master, 256)
            except OSError:
                return
            while b"\n" in buf:
                l, buf = buf.split(b"\n", 1)
                l = l.decode().strip()
                got.append(l)
                if l == "info":
                    os.write(master, b"@ok bench=1 sniffer=13 dev=cc2652p\r\n")
                elif l.startswith("rx"):
                    os.write(master, b"@ok rx len=9 sync=0f55abcd syncthr=0x1f var=2\r\n")
                    for k in range(stream):
                        os.write(master, b"@rx %d 28 a0090b81000800b1 crc=%s rssi=-4%d foff=1%d\r\n"
                                 % (1000 + 15915 * k, b"ok" if k % 13 else b"bad", k % 10, k % 7))
                        os.write(master, b"some debug line %d\r\n" % k if k == 5 else b"")
                elif l == "stop":
                    os.write(master, b"@ok stop tx=0 rx=%d err=0\r\n" % stream)
                else:
                    os.write(master, b"@ok\r\n")

    th = threading.Thread(target=device, daemon=True)
    th.start()
    env = dict(os.environ, PYTHONPATH=os.path.join(os.environ["MPMV2_DIR"], "lib", "pyserial"))
    p = subprocess.Popen([sys.executable, TOOL, "-p", os.ttyname(slave), "--log", logpath, "shell"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    for l in stdin_lines:
        p.stdin.write(l + "\n")
        p.stdin.flush()
        time.sleep(0.4)
    if interrupt_after is not None:
        time.sleep(interrupt_after)
        p.send_signal(signal.SIGINT)
        out, err = p.communicate(timeout=10)
    else:
        out, err = p.communicate(timeout=10)
    stop.set()
    return got, out, err


d = tempfile.mkdtemp()
log = os.path.join(d, "capture.log")
got, out, err = run_session(log, ["info", "! flight mode 2, sticks centred", "xn 1 1 0 0 1", "rx 9",
                                  "mark throttle low", "stop"])
text = open(log).read()
recs = [l.split(" ", 3) for l in text.splitlines()]
check(all(len(r) == 4 and r[0].endswith("Z") and r[1].isdigit() for r in recs), "every record: UTC time, monotonic ns, dir, text")
check(sum(r[2] == "<" and r[3].startswith("@rx ") for r in recs) == 40, "all 40 @rx lines saved")
check(any("crc=bad" in r[3] for r in recs) and any("rssi=-4" in r[3] and "foff=1" in r[3] for r in recs),
      "CRC result, RSSI and frequency offset kept verbatim")
check(any(r[2] == "<" and r[3].startswith("some debug line") for r in recs), "debug lines saved too (not only @ lines)")
check([r[3] for r in recs if r[2] == "M"] == ["flight mode 2, sticks centred", "throttle low"], "both markers saved")
check(not any("flight mode" in g or "throttle low" in g for g in got), "markers never sent to the dongle")
check([r[3] for r in recs if r[2] == ">"] == ["info", "xn 1 1 0 0 1", "rx 9", "stop"], "every command sent is saved")
check(out.count("@rx ") == 40, "terminal still shows every event")
check(recs[-1][3] == "session end", "session end record")
mono = [int(r[1]) for r in recs]
check(mono == sorted(mono), "records in time order")

# Ctrl+C while packets stream: the file holds everything received before the interrupt
log2 = os.path.join(d, "capture.log")
got, out, err = run_session(log2, ["rx 9"], interrupt_after=1.0, stream=200)
files = sorted(os.listdir(d))
check(files == ["capture (1).log", "capture.log"], "existing capture not overwritten: %s" % files)
t2 = open(os.path.join(d, "capture (1).log")).read()
check(t2.count("@rx ") == 200 and "session end" in t2, "after Ctrl+C: all 200 received packets and the end record are in the file")
check(open(log).read() == text, "first capture unchanged")
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
