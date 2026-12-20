if not hasattr(__import__("os"), "openpty"):
    print("SKIPPED: needs a POSIX pseudo-terminal (os.openpty) for the emulated serial device; not available on this platform")
    raise SystemExit(0)
#!/usr/bin/env python3
"""Firmware identification and device states (host/irx4/identify.py), hardware check (hwdiag.py), on pseudo-terminals.
SIMULATED devices: a HOPDIAG 3.4.1-style logger, a silent MultiProtocol-like port, a port answering like hdng-rx, the
MPM-v2 bench ready line. Checks that LISTEN sends nothing, that unknown firmware is never accepted as receive-only, and
that the hardware check opens no port."""
import os
import pty
import select
import shutil
import sys
import tempfile
import threading
import time

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(H, "..", ".."))
sys.path[:0] = [os.path.join(R, "host", "irx4"), os.path.join(R, "host", "hdcoll")]
sys.path.append(os.path.join(R, "host", "third_party", "mpmv2_cb6da60", "lib", "pyserial"))
import identify as ID  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def rec(t, seq, body):
    s = "%s,%d,%s" % (t, seq, body)
    x = 0
    for c in s:
        x ^= ord(c)
    return "%s*%02X" % (s, x)


class Dev:
    """a pseudo-terminal device: emits `chatter` lines periodically, answers `info` with `reply`, records what it got"""
    def __init__(self, chatter=(), reply=None, every=0.3):
        self.m, self.s = pty.openpty()
        self.port = os.ttyname(self.s)
        self.got, self.chatter, self.reply, self.every, self.stop = b"", list(chatter), reply, every, False
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        t = 0
        while not self.stop:
            if select.select([self.m], [], [], 0.05)[0]:
                try:
                    b = os.read(self.m, 256)
                except OSError:
                    return
                self.got += b
                if b"info" in b and self.reply:
                    os.write(self.m, (self.reply + "\r\n").encode())
            if self.chatter and time.monotonic() - t > self.every:
                t = time.monotonic()
                os.write(self.m, (self.chatter[0] + "\r\n").encode())
                self.chatter = self.chatter[1:] + self.chatter[:1]


hop = Dev([rec("S", 11, "120,IDLE,0,0,0,0"), rec("H", 12, "30000,hopdiag 3.4.1-usb,b341,AA,55,0,0,0")])
lines, ident = ID.listen(hop.port, 3.0)
check(ident["state"] == ID.TRANSMIT_CAPABLE and "HOPDIAG" in ident["firmware"] and hop.got == b"",
      "HOPDIAG 3.4.1-style log: TRANSMIT-CAPABLE (%s), identified by listening, listening stopped at the first record, nothing sent" % ident["firmware"])
check("3.4.1" in ID.classify([rec("H", 12, "30000,hopdiag 3.4.1-usb,b341,AA,55,0,0,0")])["firmware"], "the H record gives the HOPDIAG version")
silent = Dev()
lines, ident = ID.listen(silent.port, 1.5)
check(ident["state"] == ID.UNIDENTIFIED and silent.got == b"", "silent port (MultiProtocol release-like): UNIDENTIFIED, nothing sent")
lines, ident = ID.probe(silent.port)
check(ident["state"] == ID.UNIDENTIFIED and silent.got == b"info\n", "probe of a port that does not answer: UNIDENTIFIED; only 'info' was sent")
hd = Dev(reply="@ok hdng-rx=1 fw=0.2.0-candidate dev=irx4 tx=never chip=cc2500 guard=0 chips=nrf24,cc2500")
lines, ident = ID.probe(hd.port)
check(ident["state"] == ID.RECEIVE_ONLY and ident["receive_only"], "hdng-rx info reply: RECEIVE-ONLY (%s)" % ident["firmware"])
check(ID.classify(["@ok hdng-rx=1 fw=0.2.0 tx=sometimes guard=1"])["state"] == ID.TRANSMIT_CAPABLE, "hdng-rx reporting tx or guard trouble: not accepted")
check(ID.classify(["@ok hdng-rx=1 fw=none sim=hdrx-pysim tx=never guard=0"])["state"] == ID.UNIDENTIFIED, "a simulator is not accepted as a module")
check(ID.classify(["# hdng-rx ready fw=0.2.0 tx=never"])["state"] == ID.UNIDENTIFIED, "a boot line alone does not make a port receive-only")
check(ID.classify(["# mpm-v2 bench ready reset=1"])["state"] == ID.TRANSMIT_CAPABLE, "MPM-v2 bench: transmit-capable firmware (host guard enforces receive)")
check(ID.classify(["Z,5,1,ERR,BAD_CHECKSUM*00"])["state"] == ID.TRANSMIT_CAPABLE, "HOPDIAG error acknowledgement identifies HOPDIAG")
check(ID.classify(["garbage", "more"])["state"] == ID.UNIDENTIFIED, "unrecognised output: UNIDENTIFIED")
for d in (hop, silent, hd):
    d.stop = True

import hwdiag as HW  # noqa: E402
import store as ST  # noqa: E402
T = tempfile.mkdtemp(prefix="hdng_hw_")
st = ST.Store(T)
st.create("x")
rep = HW.run(T)
check(rep["ports_opened"] == 0 and os.path.isfile(rep["saved_to"]) and rep["format"] == "hdng-hwdiag/1",
      "hardware check: report saved (%s), no port opened" % os.path.basename(rep["saved_to"]))
check([c.get("name") for c in st.list()] == ["x"], "the hardware-checks folder is not taken for a collection")
shutil.rmtree(T, ignore_errors=True)
# pathway A: a MultiProtocol debug build printing XN297Dump output is recognised while listening (nothing sent)
import identify as _I  # noqa: E402
_a = _I.classify(["Protocol selected: 63, sub proto 0, rxnum 0, option 0", "XN297 dump, address length=5, bitrate=250K",
                  "RX on channel: 69, Time: 5004us P: 80 80 00 80"])
check(_a["state"] == _I.TRANSMIT_CAPABLE and _a.get("passive_recording") and not _a["receive_only"],
      "MultiProtocol debug build with XN297Dump output: transmit-capable firmware, passive recording only")
_b = _I.classify(["Protocol selected: 86, sub proto 0, rxnum 0, option 0"])
check(_b["state"] == _I.TRANSMIT_CAPABLE and not _b.get("passive_recording") and "XN297Dump" in _b["note"],
      "debug build running another protocol: not recordable, the radio setting is explained")
_c = _I.classify(["RX: 27853us C=24 Enhanced pid=0 S=Y A= 55 08 00 92 14 P(9)= B0 01 7F FF 7F 10 00 10 42"])
check(_c.get("passive_recording"), "the enhanced (fixed-channel) dump output is recognised too")

print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
