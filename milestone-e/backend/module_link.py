"""The serial session's connection to the module, through hopdiag-ng/host/p51ctl_link.py (the primary session's Link,
used as it is): a fresh nonce at every open, the exact fw= identity from the authorization record, stale replies from
an earlier connection filtered, unsolicited REVOKED_* notices collected, STOP on close.

Emulation only (G-5): the transport is a virtual port to the emulated compiled image. Nothing here opens a real port.
`LinkModule` offers the small interface the Workbench uses (cmd, passes, advance, notices, sent), so the Workbench's
transaction, continuity and evidence code is the same for emulated and serial sessions."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "hopdiag-ng/host"))
import p51ctl_link as L  # noqa: E402


class VirtualPort:
    """A Link transport over the emulated module: the bytes the firmware writes to USB, the firmware's own clock."""

    def __init__(self, em, step_ms=10):
        self.em, self.step_ms, self.raw, self.closed, self.t_closed = em, step_ms, bytearray(), False, 0.0
        radio = em.r
        orig = radio.collect

        def collect():                                   # keep the bytes the emulator consumes (whole lines), before it parses them
            before = bytes(em.b.host_in)
            orig()
            self.raw += before[:len(before) - len(em.b.host_in)]
        radio.collect = collect

    def write(self, data):
        if self.closed:
            raise OSError("the virtual port is closed")
        self.em.b.host_write(bytes(data))

    def read(self):
        if self.closed:                                   # nothing arrives on a closed port, but the clock still runs,
            self.t_closed += self.step_ms / 1000.0        # so a reader with a deadline returns
            return b""
        self.em.pass_(self.step_ms)                       # the firmware runs while the host waits
        out, self.raw = bytes(self.raw), bytearray()
        return out

    def now(self):
        return self.em.r.t / 1000.0 + self.t_closed

    def idle(self):
        pass

    def close(self):
        self.closed = True


class LinkModule:
    """The Workbench's module interface, with every command going through p51ctl_link.Link."""

    def __init__(self, em, expect_fw):
        self.em, self.port = em, VirtualPort(em)
        self.link = L.Link(self.port, expect_fw=expect_fw, timeout=1.0)
        self.r, self.b, self.sent, self.p_lines = em.r, em.b, [], []
        self.t_wall = time.monotonic()

    def open(self):
        return self.link.open()                            # raises FirmwareChanged / FirmwareSuperseded / ProtocolError

    @property
    def notices(self):
        return [(r.code, r.line) for r in self.link.revocations]

    def cmd(self, body, passes=3):
        """One command through Link; its reply line, or None (no reply, or a verb this firmware does not advertise)."""
        self.sent.append(body)
        verb, *args = body.split()
        try:
            r = self.link.command(verb, *args)
        except L.Unsupported:
            return None
        return r.line if r is not None else None

    def passes(self, n, ms=10):
        self.link.pump(n * ms / 1000.0)

    def advance(self, keepalive):
        """Bring the firmware's clock up to the wall clock; PING at least every 500 ms while the computer holds control."""
        now = time.monotonic(); dt = now - self.t_wall; self.t_wall = now
        while dt > 0:
            step = min(dt, 0.5); dt -= step
            if keepalive():
                self.link.command("PING", timeout=0.4)
            self.link.pump(step)

    def close(self):
        if not self.port.closed:                           # once only
            self.link.close()                              # STOP first if the module may still be armed

    def link_state(self):
        lk = self.link
        return {"fw": lk.fw, "nonce_verified": lk.nonce_verified, "session": lk.session, "stale_replies": lk.stale_replies,
                "bad_lines": lk.bad_lines, "unattributed": len(lk.unattributed), "revocations": [r.code for r in lk.revocations]}

    code = staticmethod(lambda line: None if not line else line.split(",")[3])
    ok = staticmethod(lambda line: bool(line) and line.split(",")[2] == "OK")
