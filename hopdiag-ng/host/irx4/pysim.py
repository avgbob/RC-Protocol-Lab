"""Pure-Python model of the IRX4 receive-only firmware over a simulated air timeline (SIMULATION ONLY).

It is a transport for link.Link: it accepts the firmware's command lines and produces the firmware's output lines,
with the same limits and the same refusals as firmware/irx4_rx/hdrx.c. It exists so that the whole application can
be exercised on any computer without hardware and without a C compiler. host/tests/test_irx4_sim_conformance.py
compares it with the firmware core itself (compiled for the host) on the same air timeline.

The air timeline is a world object with the interface of sim/synthetic_tx.SynthWorld:
  frames_between(t0_us, t1_us) -> [(t_us, mhz_above_2400, _, key, _, dBm, kind)], air_bits(f) -> bytes,
  rate_of(f), level(f, mhz), airtime_us(f)
It models no transmitter: there is no transmit state to model."""
from __future__ import annotations

import collections
import random
import time

CHIPS = ("nrf24", "cc2500", "a7105", "cyrf6936")
# The simulator is not module firmware. It identifies itself as a simulator and states which firmware source it models;
# it never reports a module firmware version (fw=none), so a simulated session cannot be mistaken for a real module.
SIM_NAME = "hdrx-pysim"
SIM_VERSION = "0.3.1"                 # version of this Python model
MODELS_FIRMWARE = "0.3.1-candidate"   # HDRX_VERSION of the firmware source (firmware/irx4_rx/hdrx.h) this model follows


def _bits(b):
    return [(x >> (7 - j)) & 1 for x in b for j in range(8)]


def _find(hay, needle, start=0):
    n = len(needle)
    for i in range(start, len(hay) - n + 1):
        if hay[i:i + n] == needle:
            return i
    return -1


class PySim:
    virtual = True

    def __init__(self, world, seed=3, present=CHIPS, chunk_us=50_000):
        self.w = world
        self.rnd = random.Random(seed)
        self.present = {c: c in present for c in CHIPS}
        self.out = collections.deque()
        self.buf = b""
        self.now = 1_000_000
        self.chunk = chunk_us
        self.chip, self.rate, self.dev, self.bw, self.ch = "nrf24", 1_000_000, 160000, 812000, 0
        self.sync, self.sync_bits = b"", 0
        self.mode = None
        self.n_raw = self.n_drop = 0
        self.usb_drop_bytes = 0            # USB output bytes the module dropped (cumulative); tests inject losses here (SIM-02)
        self.busy_until = 0
        self.out.append("# hdng-rx ready fw=none sim=%s model=%s models-fw=%s tx=never" % (SIM_NAME, SIM_VERSION, MODELS_FIRMWARE))

    # the simulated operator: the application sets the phase when the operator prompt is answered
    @property
    def phase(self):
        return getattr(self, "_phase", None)

    @phase.setter
    def phase(self, p):
        # the simulated operator acts when the next acquisition starts: idle reads advance the model clock, so applying
        # the state change at once would let a short event that follows the action (a bind) pass before the capture
        self._phase = p
        self._pending_phase = True
        if not hasattr(self.w, "set_phase") and p is not None and hasattr(self.w, "tx_on"):
            self.w.tx_on = p not in ("tx_off", "rx_only")

    def _apply_phase(self):
        if getattr(self, "_pending_phase", False) and hasattr(self.w, "set_phase"):
            self.w.set_phase(self._phase, self.now)
        self._pending_phase = False

    # ------------------------------------------------------------------ transport interface
    def write(self, b):
        self.buf += b
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            self.now += 500
            text = line.decode("ascii", "replace").strip()
            if text.split()[:1] and text.split()[0] in ("rxraw", "rssiscan", "rssitrace"):
                self._apply_phase()
            self._command(text)

    def readline(self, timeout):
        if not self.out:
            if self.mode:
                self._step()
            else:
                self.now += self.chunk
                self.out.append("#tick %d" % self.now)
                time.sleep(0.0005)
        return self.out.popleft() if self.out else None

    def close(self):
        self.mode = None

    # ------------------------------------------------------------------ commands (same replies as hdrx.c)
    def _ok(self, s):
        self.out.append("@ok " + s)

    def _err(self, s):
        self.out.append("@err " + s)

    def _command(self, l):
        w = l.split()
        if not w:
            return
        if w[0] == "stop":
            self.mode = None
            return self._ok("stop raw=%d drop=%d ovf=0" % (self.n_raw, self.n_drop))
        if w[0] == "info":
            return self._ok("hdng-rx=1 fw=none sim=%s model=%s models-fw=%s device=simulated tx=never chip=%s rate=%d dev=%d bw=%d ch=%d sync=%s bits=%d mode=%d "
                            "guard=0 raw=%d drop=%d ovf=0 usbdrop=%d chips=%s"
                            % (SIM_NAME, SIM_VERSION, MODELS_FIRMWARE, self.chip, self.rate, self.dev, self.bw, self.ch, self.sync.hex(), self.sync_bits,
                               0 if not self.mode else 1, self.n_raw, self.n_drop, self.usb_drop_bytes,
                               ",".join("%s:%d" % (c, self.present[c]) for c in CHIPS)))
        if self.mode:
            return self._err("busy: stop first")
        if w[0] == "chip" and len(w) == 2:
            if w[1] not in CHIPS:
                return self._err("chip nrf24|cc2500|a7105|cyrf6936")
            self.chip = w[1]
            self.cyr_bind = False
            return self._ok("chip=%s present=%d" % (w[1], self.present[w[1]]))
        if w[0] == "preset" and len(w) == 2:
            p = {"nrf250k": (250000, 127000, 464000), "nrf1m": (1000000, 160000, 812000), "nrf2m": (2000000, 320000, 812000)}
            if w[1] == "dsmbind":
                if self.chip != "cyrf6936":
                    return self._err("preset dsmbind is cyrf6936 only")
                self.cyr_bind = True
                return self._ok("preset=dsmbind code=d7a154b15e89ae86 sdr=1 crc=none len=none")
            if w[1] not in p:
                return self._err("preset nrf250k|nrf1m|nrf2m|dsmbind")
            self.cyr_bind = False
            self.rate, self.dev, self.bw = p[w[1]]
            return self._ok("preset=%s rate=%d" % (w[1], self.rate))
        if w[0] == "phy" and len(w) >= 2 and all(x.isdigit() for x in w[1:]) and int(w[1]):
            r = int(w[1])
            d = int(w[2]) if len(w) > 2 else 0
            b = int(w[3]) if len(w) > 3 else 0
            self.rate, self.dev = r, d or r // 2
            self.bw = b if b > 1000 else 812000 if r >= 300000 else 464000 if r >= 150000 else 232000 if r >= 60000 else 102000
            return self._ok("rate=%d dev=%d bw=%d" % (self.rate, self.dev, self.bw))
        if w[0] == "ch" and len(w) == 2:
            if not w[1].isdigit() or int(w[1]) > 125:
                return self._err("ch 0..125")
            self.ch = int(w[1])
            return self._ok("ch=%d freq=%d" % (self.ch, 2400 + self.ch))
        if w[0] == "chplan" and w[1:] == ["2400000000", "1000000"]:
            return self._ok("chplan base=2400000000 step=1000000")
        if w[0] == "sync" and len(w) == 2:
            if w[1] == "none":
                self.sync, self.sync_bits = b"", 0
                return self._ok("sync=none bits=0")
            if len(w[1]) % 2 or not 4 <= len(w[1]) <= 10:
                return self._err("sync 16..40 bits hex")
            try:
                s = bytes.fromhex(w[1])
            except ValueError:
                return self._err("sync hex")
            self.sync, self.sync_bits = s, 8 * len(s)
            return self._ok("sync=%s bits=%d" % (s.hex(), self.sync_bits))
        if w[0] == "rxraw" and len(w) == 3 and w[1].isdigit() and w[2].isdigit() and 0 < int(w[1]) <= 64:
            n, thr = int(w[1]), -int(w[2])
            if not self.sync_bits and self.chip != "cc2500" and not (self.chip == "cyrf6936" and getattr(self, "cyr_bind", False)):
                return self._err("sync not set (sync none is cc2500 only; cyrf6936 needs preset dsmbind)")
            e = self._cfg(True, n)
            if e:
                return self._err(e)
            eff = self.sync_bits
            if self.chip == "cc2500" and self.sync_bits == 32 and self.sync[:2] != self.sync[2:]:
                eff = 16
            self.mode = {"kind": "raw", "len": n, "thr": thr, "t": self.now, "eff": eff}
            self.busy_until = 0
            return self._ok("rxraw len=%d syncbits=%d chip=%s ch=%d rate=%d" % (n, eff, self.chip, self.ch, self.rate))
        if w[0] == "rssiscan" and len(w) == 5 and all(x.isdigit() for x in w[1:]):
            a, b, ms, t = map(int, w[1:])
            if a > b or b > 125 or not ms or ms > 5000:
                return self._err("rssiscan <first> <last> <ms> <-dBm>")
            keep = self.ch
            for c in (a, b):
                self.ch = c
                e = self._cfg(False, 0)
                if e:
                    self.ch = keep
                    return self._err(e)
            self.ch = keep
            self.mode = {"kind": "scan", "c": a, "last": b, "ms": ms, "thr": -t}
            return self._ok("rssiscan chip=%s" % self.chip)
        if w[0] == "rssitrace" and len(w) >= 3 and all(x.isdigit() for x in w[1:]):
            ms, t = int(w[1]), int(w[2])
            e = self._cfg(False, 0)
            if e:
                return self._err(e)
            self.mode = {"kind": "trace", "t0": self.now, "end": self.now + ms * 1000, "thr": -t, "t": self.now}
            return self._ok("rssitrace chip=%s ch=%d t0=%d" % (self.chip, self.ch, self.now & 0xFFFFFFFF))
        return self._err("unknown or not a receive command")

    def _cfg(self, packets, n):
        c = self.chip
        if not self.present[c]:
            return "chip %s not responding" % c
        if c == "nrf24":
            if self.rate not in (250000, 1000000, 2000000):
                return "rate nrf24 250000|1000000|2000000"
            if packets and (self.sync_bits % 8 or not 16 <= self.sync_bits <= 40):
                return "sync nrf24 16(experimental)|24|32|40 bits"
            if packets and not 1 <= n <= 32:
                return "len nrf24 1..32"
        elif c == "cc2500":
            if not 1200 <= self.rate <= 500000:
                return "rate cc2500 1200..500000"
            if self.ch > 85:
                return "ch cc2500 0..85"
            if packets and self.sync_bits not in (0, 16, 32):
                return "sync cc2500 none|16|32 bits"
            if packets and not 1 <= n <= 61:
                return "len cc2500 1..61"
        elif c == "a7105":
            if 500000 % self.rate or 500000 // self.rate > 256:
                return "rate a7105 500000/n"
            if self.ch > 84:
                return "ch a7105 0..84"
            if packets and self.sync_bits != 32:
                return "sync a7105 32 bits"
            if packets and not 1 <= n <= 64:
                return "len a7105 1..64"
        else:
            if packets and not getattr(self, "cyr_bind", False):
                return "unsupported cyrf6936 capture needs the transmitter's DSSS codes (only preset dsmbind is receivable blind)"
            if packets and n > 16:
                return "len cyrf6936 dsmbind 1..16"
            if self.ch > 98:
                return "ch cyrf6936 0..98"
        return None

    # ------------------------------------------------------------------ air
    def _rate_ok(self, f):
        r = self.w.rate_of(f)
        return abs(self.rate - r) <= (0.02 * r if self.chip == "cc2500" else 0)

    def _noise(self, ch):
        lo, hi = getattr(self.w, "wifi", (0, -1))
        return (0.08, -72) if lo <= ch <= hi else (0.0, -100)

    def _flag(self):
        return {"nrf24": " rpd=1", "cc2500": ""}.get(self.chip, " uncal=1")

    def _level_out(self, lv):
        if self.chip == "nrf24":
            return -64 if lv > -64 else -100
        return lv

    def _step(self):
        m = self.mode
        if m["kind"] == "raw" and self.chip == "cyrf6936":
            m["t"] += self.chunk                         # the worlds hold no DSSS frames: nothing to receive (model limit)
            return
        if m["kind"] == "raw":
            t0, t1 = m["t"], m["t"] + self.chunk
            for f in self.w.frames_between(t0, t1):
                lv = self.w.level(f, self.ch)
                if lv < -92 or not self._rate_ok(f) or f[0] < self.busy_until:
                    continue
                air = _bits(self.w.air_bits(f))
                r = self.w.rate_of(f)
                if self.chip == "cc2500" and not self.sync_bits:
                    if lv < -82:
                        continue
                    pos = 2 + (f[0] // 7) % 4            # bits lost while the receiver settles (model)
                else:
                    pat = _bits(self.sync if m["eff"] == self.sync_bits else self.sync[2:])
                    p = _find(air, pat)
                    if p < 0:
                        continue
                    pos = p + len(pat)
                data = air[pos:pos + 8 * m["len"]]
                data += [self.rnd.getrandbits(1) for _ in range(8 * m["len"] - len(data))]
                hx = "".join("%02x" % int("".join(map(str, data[i:i + 8])), 2) for i in range(0, len(data), 8))
                t = int(f[0] + pos * 1e6 / r)
                self.busy_until = t + int(8 * m["len"] * 1e6 / r)
                if self.chip == "nrf24":
                    if m["thr"] > -64 and lv <= -64:
                        self.n_drop += 1
                        continue
                    self.out.append("@raw %d %d %s rpd=%d" % (t & 0xFFFFFFFF, self.ch, hx, lv > -64))
                elif self.chip == "a7105":
                    self.out.append("@raw %d %d %s lvl=%d" % (t & 0xFFFFFFFF, self.ch, hx, max(8, min(160, (-20 - lv) * 2))))
                else:
                    if lv < m["thr"]:
                        self.n_drop += 1
                        continue
                    self.out.append("@raw %d %d %s rssi=%d" % (t & 0xFFFFFFFF, self.ch, hx, lv))
                self.n_raw += 1
            m["t"] = self.now = t1
            self.out.append("#tick %d" % self.now)
        elif m["kind"] == "scan":
            c, dur = m["c"], m["ms"] * 1000
            t0 = self.now
            busy_us, mx = 0, -99 + self.rnd.randint(0, 4)
            for f in self.w.frames_between(t0, t0 + dur):
                lv = self.w.level(f, c)
                if lv > mx:
                    mx = lv
                if lv >= m["thr"]:
                    busy_us += self.w.airtime_us(f)
            nb, nlv = self._noise(c)
            if nb:
                mx = max(mx, nlv + self.rnd.randint(-4, 4))
                if nlv >= m["thr"]:
                    busy_us += int(dur * nb * (0.5 + self.rnd.random()))
            mx = self._level_out(mx)
            if self.chip == "nrf24" and mx < -64:
                busy_us = 0
            self.out.append("@rssi %d %d busy=%d/1000 max=%d%s" % (c, 2400 + c, min(1000, busy_us * 1000 // dur), mx, self._flag()))
            self.now = t0 + dur + 1000
            self.out.append("#tick %d" % self.now)
            if c >= m["last"]:
                self.mode = None
                self.out.append("@end rssiscan")
            else:
                m["c"] = c + 1
        else:
            t1 = min(m["end"], m["t"] + self.chunk)
            for f in self.w.frames_between(m["t"], t1):
                lv = self._level_out(self.w.level(f, self.ch))
                if lv >= m["thr"]:
                    self.out.append("@burst %d %d max=%d%s" % (f[0] - m["t0"], self.w.airtime_us(f) + 20, lv, self._flag()))
            m["t"] = self.now = t1
            self.out.append("#tick %d" % self.now)
            if t1 >= m["end"]:
                self.mode = None
                self.out.append("@end rssitrace")
