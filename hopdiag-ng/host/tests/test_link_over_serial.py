#!/usr/bin/env python3
"""The existing cases of test_p51ctl_link.py, unchanged, run again with p51ctl_link.SerialTransport between Link and the
same emulated devices (P-14 part A, J-40). No new cases. Each device is reached through a stand-in for serial.Serial, so
Link uses the adapter's own read, write, clock and close. No module, no hardware port.
    python3 test_link_over_serial.py -v
Two suites that drive Link against a compiled image can be run the same way:
    python3 test_link_over_serial.py test_dtr_race --elf <c2 elf> --nm <nm>
    python3 test_link_over_serial.py test_reconnect_latch_c3x --elf <elf> --c2 <c2 elf> --nm <nm> --fw <identity>"""
import argparse, importlib, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_p51ctl_link as T   # noqa: E402
L = T.L
OPENED = []


class Device:
    """serial.Serial over a test's emulated device: every poll is one of the device's passes, as on the direct link."""
    dtr = None

    def __init__(self, t): self.t, self.buf = t, b""
    def __call__(self, name, baud, **kw): OPENED.append(self); return self

    @property
    def in_waiting(self):
        if not self.buf: self.buf = self.t.read()
        return len(self.buf)

    def read(self, n=1): r, self.buf = self.buf[:n], self.buf[n:]; return r
    def write(self, data): self.t.write(data); return len(data)
    def close(self): self.t.close()


_init = L.Link.__post_init__


def over_serial(self):
    if not isinstance(self.transport, L.SerialTransport):
        self.transport = L.SerialTransport("emulated", serial_factory=Device(self.transport))
    _init(self)


if __name__ == "__main__":
    L.Link.__post_init__ = over_serial
    ap = argparse.ArgumentParser(); ap.add_argument("suite", nargs="?"); ap.add_argument("-v", action="store_true")
    for x in ("--elf", "--nm", "--c2", "--fw"): ap.add_argument(x)
    a = ap.parse_args(); M = T; least = 20
    if a.suite:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "takeover/verification"))
        M = importlib.import_module(a.suite); M.A = a; least = 1
    r = unittest.TextTestRunner(verbosity=2 if a.v else 1).run(unittest.defaultTestLoader.loadTestsFromModule(M))
    print(f"{len(OPENED)} connections went through SerialTransport")
    sys.exit(0 if r.wasSuccessful() and len(OPENED) >= least else 1)
