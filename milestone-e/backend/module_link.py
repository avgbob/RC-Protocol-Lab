"""The serial session's connection to the module, through hopdiag-ng/host/p51ctl_link.py (the primary session's Link,
used as it is): a fresh nonce at every open, the exact fw= identity from the authorization record, stale replies from
an earlier connection filtered, unsolicited REVOKED_* notices collected, STOP on close.

Two transports beneath the same Link (G-10, J-40): the virtual port to the emulated compiled image (VirtualPort), and
the module's real port through the primary session's SerialTransport, a plain adapter on pyserial. No serial code of
our own: `Capture` only keeps a copy of the bytes, with times, as evidence. `VirtualSerial` is a stand-in for
serial.Serial in tests, so that the real-port path runs offline over the emulated module (serial_factory).
`LinkModule` offers the small interface the Workbench uses (cmd, passes, advance, notices, sent), so the Workbench's
transaction, continuity and evidence code is the same for emulated and serial sessions."""
from __future__ import annotations

import json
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


class Capture:
    """Every byte to and from the module, with its time, as evidence (G-10 point 9). It wraps a transport and changes
    nothing in what passes through; entries are appended to a file as they come."""

    def __init__(self, transport, path):
        self.t, self.path, self.t0 = transport, Path(path), time.monotonic()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(self.path, "ab")
        self.entries = 0

    def _log(self, d, data, note=None):
        rec = {"t_ms": round((time.monotonic() - self.t0) * 1000, 1), "dir": d, "hex": bytes(data).hex(),
               "text": bytes(data).decode("latin-1")}
        if note:
            rec["note"] = note
        self.f.write((json.dumps(rec, sort_keys=True) + "\n").encode("utf-8")); self.f.flush(); self.entries += 1

    def write(self, data):
        try:
            self.t.write(data)
        except OSError as e:
            self._log("tx", data, f"write failed: {e}"); raise
        self._log("tx", data)

    def read(self):
        data = self.t.read()
        if data:
            self._log("rx", data)
        return data

    def now(self):
        return self.t.now()

    def idle(self):
        self.t.idle()

    @property
    def closed(self):
        return bool(getattr(self.t, "_closed", False) or getattr(self.t, "_dead", None) or getattr(self.t, "closed", False))

    @property
    def freed(self):
        """True only when the serial object itself is closed (PB-01): pyserial's is_open is false, or it never opened."""
        s = getattr(self.t, "s", None)
        return s is None or not getattr(s, "is_open", False)

    @property
    def name(self):
        return getattr(self.t, "name", None)

    def close(self):
        try:
            self.t.close()
        finally:
            try:
                self.f.close()
            except Exception:
                pass


class VirtualSerial:
    """A stand-in for serial.Serial over the emulated module, for offline tests of the real-port path (serial_factory).
    The emulated firmware runs as long as the wall clock, so leases and the 2 s link watchdog act in real time."""

    def __init__(self, em, name="virtual", busy=False, missing=False):
        import errno  # noqa: PLC0415
        if missing:
            raise FileNotFoundError(errno.ENOENT, f"could not open port {name}: No such file or directory")
        if busy:
            raise PermissionError(errno.EBUSY, f"could not open port {name}: Device or resource busy")
        self.em, self.name, self.buf, self.is_open, self.dtr, self.t = em, name, bytearray(), True, False, time.monotonic()
        r = em.r; orig = r.collect

        def collect():
            before = bytes(em.b.host_in)
            orig()
            self.buf += before[:len(before) - len(em.b.host_in)]
        r.collect = collect

    def _run(self):
        now = time.monotonic(); ms = max(1, min(1000, int((now - self.t) * 1000))); self.t = now
        self.em.pass_(ms)

    @property
    def in_waiting(self):
        if not self.is_open:
            raise OSError("the port is closed")
        self._run()
        return len(self.buf)

    def read(self, n=1):
        if not self.is_open:
            raise OSError("the port is closed")
        if not self.buf:
            self._run()
        out = bytes(self.buf[:n]); del self.buf[:n]
        return out

    def write(self, data):
        if not self.is_open:
            raise OSError("the port is closed")
        self.em.b.host_write(bytes(data))
        return len(data)

    def close(self):
        self.is_open = False


class LinkModule:
    """The Workbench's module interface, with every command going through p51ctl_link.Link. `em` is the emulated module
    behind the virtual port; with a real port (`transport` given) there is none, and time is the wall clock."""

    def __init__(self, em, expect_fw, transport=None):
        self.em = em
        self.real = transport is not None
        self.port = transport if self.real else VirtualPort(em)
        self.link = L.Link(self.port, expect_fw=expect_fw, timeout=1.0)
        self.r, self.b = (em.r, em.b) if em is not None and not self.real else (None, None)
        self.sent, self.p_lines = [], []
        self.t_wall = time.monotonic()
        self.stop_confirmed = None
        self._closed = False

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
        """Virtual port: bring the firmware's clock up to the wall clock, PING at least every 500 ms while the computer
        holds control. Real port: the module runs on its own; read what has arrived (the keep-alive is the backend's thread)."""
        if self.real:
            self.link.pump(0)
            return
        now = time.monotonic(); dt = now - self.t_wall; self.t_wall = now
        while dt > 0:
            step = min(dt, 0.5); dt -= step
            if keepalive():
                self.link.command("PING", timeout=0.4)
            self.link.pump(step)

    def ping(self):
        """Keep-alive: PING only, never RENEW (a lease ends when it ends)."""
        self.link.command("PING", timeout=0.4)

    def close(self):
        """STOP first if the module may still be armed, then free the port; once only, also after the port failed (PB-01:
        a dead adapter still holds its serial object until Link.close() closes it). Returns whether STOP was confirmed
        (None: nothing had to be stopped)."""
        if not self._closed:
            self._closed = True
            self.stop_confirmed = self.link.close()        # never raises; frees the port in every case
        return self.stop_confirmed

    def port_freed(self):
        """Whether the port is really free now: the serial object closed (real port), the virtual port closed."""
        return self.port.freed if self.real else bool(self.port.closed)

    def link_state(self):
        lk = self.link
        return {"fw": lk.fw, "nonce_verified": lk.nonce_verified, "session": lk.session, "stale_replies": lk.stale_replies,
                "bad_lines": lk.bad_lines, "unattributed": len(lk.unattributed), "revocations": [r.code for r in lk.revocations]}

    code = staticmethod(lambda line: None if not line else line.split(",")[3])
    ok = staticmethod(lambda line: bool(line) and line.split(",")[2] == "OK")
