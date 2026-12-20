"""Virtual-time model of the IRX4 module's output path, for tests and replays (no hardware, no RF).

Models what CAPTURE_DEFECT_ROOT_CAUSES.md traced in firmware/irx4_rx/irx4_rx.ino:
  * every line (event or reply) goes whole into a 2048-byte ring; a line that does not fit is dropped whole and its
    bytes are added to the cumulative `usbdrop` counter (hal_write);
  * the ring drains to the host over USB only while the host side has room: here a host-side buffer of `host_buf`
    bytes stands for the operating system's serial driver buffer (its real size is not known; tests state the value
    they use and check the result does not hinge on it);
  * `info` and `stop` are answered while a capture runs (hdrx.c command()); `info` reports usbdrop but no device time.

Device time is a 32-bit microsecond counter that wraps (2^32 us = 71.6 min); `dev0_us` sets where it starts so tests
can put a wrap inside a capture. `drift_ppm` makes the device clock run fast or slow against the host clock.

Host behaviour is a separate object: `host_continuous(...)` reads every poll interval (the new reader);
`host_with_stalls(...)` stops reading during given intervals (the old engine decoding the pre-action recording)."""
from __future__ import annotations

import random

WRAP = 1 << 32


class SimModule:
    def __init__(self, line_source, ring=2048, host_buf=4096, usb_bytes_per_ms=640, dev0_us=0, drift_ppm=0.0,
                 host_t0=0.0):
        """line_source(dev_us_unwrapped) -> list of line texts (without newline) emitted at that device microsecond
        is too fine-grained; instead line_source is an iterable of (dev_us_unwrapped, text_builder) sorted by time,
        where text_builder(dev_us_wrapped) returns the line text."""
        self.src = iter(line_source)
        self.next_ev = next(self.src, None)
        self.ring_size = ring
        self.ring = bytearray()
        self.host_buf_size = host_buf
        self.host_buf = bytearray()
        self.usb_rate = usb_bytes_per_ms
        self.dev0 = dev0_us
        self.k = 1.0 + drift_ppm * 1e-6
        self.host_t0 = host_t0
        self.t = host_t0                      # current host time (s)
        self.streaming = False
        self.usbdrop = 0
        self.emitted = []                     # (dev_us_unwrapped, text, delivered_to_ring)
        self.cmd_q = []
        self.raw_n = 0

    # device clock --------------------------------------------------------
    def dev_us(self, host_t):
        """unwrapped device time at a host time"""
        return self.dev0 + int(round((host_t - self.host_t0) * 1e6 * self.k))

    def host_t_of(self, dev_us):
        return self.host_t0 + (dev_us - self.dev0) / 1e6 / self.k

    # firmware output ------------------------------------------------------
    def _write_line(self, text):
        b = (text + "\n").encode("ascii")
        if len(b) > self.ring_size - 1 - len(self.ring):
            self.usbdrop += len(b)
            return False
        self.ring += b
        return True

    def _command(self, line):
        w = line.split()
        if not w:
            return
        if w[0] == "info":
            self._write_line("@ok hdng-rx=1 fw=sim dev=irx4 tx=never chip=nrf24 rate=1000000 guard=0 raw=%d drop=0 ovf=0 "
                             "usbdrop=%d chips=nrf24:1,cc2500:1,a7105:1,cyrf6936:1" % (self.raw_n, self.usbdrop))
        elif w[0] == "stop":
            self.streaming = False
            self._write_line("@ok stop raw=%d drop=0 ovf=0" % self.raw_n)
        elif w[0] == "rxraw":
            self.streaming = True
            self._write_line("@ok rxraw len=%s syncbits=24 chip=nrf24" % w[1])
        else:
            self._write_line("@ok %s" % line)

    def advance(self, to_t, step=0.001):
        """run the module up to host time to_t"""
        while self.t < to_t:
            nt = min(to_t, self.t + step)
            dev_end = self.dev_us(nt)
            while self.cmd_q:
                self._command(self.cmd_q.pop(0))
            while self.next_ev is not None and self.next_ev[0] <= dev_end:
                d, build = self.next_ev
                if self.streaming:
                    text = build(d % WRAP)
                    ok = self._write_line(text)
                    self.raw_n += 1
                    self.emitted.append((d, text, ok))
                self.next_ev = next(self.src, None)
            n = min(len(self.ring), int(self.usb_rate * (nt - self.t) * 1000) or 64, self.host_buf_size - len(self.host_buf))
            if n > 0:
                self.host_buf += self.ring[:n]
                del self.ring[:n]
            self.t = nt

    # host side -------------------------------------------------------------
    def host_read(self, maxn=1 << 20):
        b = bytes(self.host_buf[:maxn])
        del self.host_buf[:maxn]
        return b

    def host_write(self, line):
        self.cmd_q.append(line)


def raw_line_source(rate_hz, start_dev_us, end_dev_us, ch=21, nbytes=32, seed=1, jitter_us=40):
    """synthetic @raw lines at about rate_hz between two device times (unwrapped); the payload is random hex (the
    reader and the segmenter never look at it)"""
    rnd = random.Random(seed)
    per = 1e6 / rate_hz
    t = float(start_dev_us)
    while t < end_dev_us:
        d = int(t + rnd.uniform(-jitter_us, jitter_us))
        payload = "".join("%02x" % rnd.randrange(256) for _ in range(nbytes))
        yield d, (lambda w, p=payload: "@raw %d %d %s rpd=1" % (w, ch, p))
        t += per


def replay_line_source(dev_lines):
    """(dev_us_unwrapped, original line text) pairs, e.g. a stored session's @raw lines; the stored timestamp field is
    replaced by the wrapped device time so a shifted replay keeps the same format"""
    for d, text in dev_lines:
        p = text.split(" ", 2)
        rest = p[2] if len(p) > 2 else ""
        yield d, (lambda w, r=rest: "@raw %d %s" % (w, r))


def host_continuous(mod, core, until_t, poll_s=0.01, decode_cost_s_per_line=0.0):
    """the new reader: reads every poll interval whatever else the host is doing (analysis runs elsewhere)"""
    while mod.t < until_t:
        mod.advance(min(until_t, mod.t + poll_s))
        core.feed(mod.host_read(), mod.t)


def host_with_stalls(mod, core, until_t, stalls, poll_s=0.01):
    """the old reading pattern: reads every poll interval except inside the (t0, t1) stall intervals"""
    while mod.t < until_t:
        nt = min(until_t, mod.t + poll_s)
        mod.advance(nt)
        if not any(a <= nt < b for a, b in stalls):
            core.feed(mod.host_read(), mod.t)


class SimTransport:
    """a SimModule behind the transport interface of the continuous reader, running on a virtual clock that advances
    `speed` times faster than real time (so a 6-minute wait takes 18 s at speed 20). Pass `clock` to the reader so the
    store's host times are virtual too. `cut()` makes the next read fail (port lost); `factory()` hands out the same
    module again for a reconnect (the module keeps running, as a USB re-enumeration without reset would)."""

    def __init__(self, mod, speed=1.0, read_stall=None):
        import threading
        self.mod = mod
        self.speed = speed
        self.t0 = time_monotonic()
        self.v0 = mod.t
        self.lock = threading.RLock()
        self.cut_pending = False
        self.closed = False
        self.read_stall = read_stall          # callable(virtual_t) -> True while the host must not read

    def clock(self):
        return self.v0 + (time_monotonic() - self.t0) * self.speed

    def read_chunk(self, timeout):
        import time as _t
        _t.sleep(min(timeout, 0.002))
        with self.lock:
            if self.closed:
                raise OSError("port closed")
            self.mod.advance(self.clock())
            if self.cut_pending:
                self.cut_pending = False
                self.closed = True
                self.mod.host_read()          # what the host-side buffer held is gone with the port
                raise OSError("device disconnected")
            if self.read_stall and self.read_stall(self.mod.t):
                return b""
            return self.mod.host_read()

    def write(self, b):
        with self.lock:
            if self.closed:
                raise OSError("port closed")
            for line in b.decode("ascii").splitlines():
                self.mod.host_write(line)

    def close(self):
        self.closed = True

    def cut(self):
        self.cut_pending = True

    def factory(self):
        with self.lock:
            self.closed = False
            return self


def time_monotonic():
    import time as _t
    return _t.monotonic()
