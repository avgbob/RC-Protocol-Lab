#!/usr/bin/env python3
"""SIMULATED mpm-v2 bench instrument (not hardware): answers the bench line protocol on a pseudo-terminal from a
simulated RF world, so HOPDIAG-NG's real adapter (upstream mpm_bench.Bench underneath) and the AUTO discovery
workflow run unchanged against it.

World: air frames produced by the PRODUCTION SGF22 driver (sim/world_host, unmodified driver) and encoded with
mpm-v2's own frame.c (xn297probe.encode), aircraft replies 489 us after the packet they answer (the latency measured
on the stock system, an assumption here), Wi-Fi-like noise bursts on a block of channels, RSSI falling 12 dB per MHz
away from a frame's channel. Commands: info, preset, phy, sync, xn, xaddr, prefix, ch, freq, rx, rxraw, rssiscan,
rssitrace, stop (all others: @err). Time runs SPEED x faster than real time.

Decoding is physical, not looked up: framed `rx` and `rxraw` search the configured sync word bit by bit in each
frame's air bits (preamble included), so a wrong sync, rate or address yields nothing or garbage, as on air."""
from __future__ import annotations

import os
import random
import select
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "host", "xn297probe"))
import xn297probe  # noqa: E402

PREAMBLE = bytes.fromhex("aaaaaa0c710f55")      # 0xAA run before the XN297 preamble, as transmitted bits


class World:
    def __init__(self, oracle_world, sgf22_src_unused=None, ident="000008B1", bind=1, callbacks=12000, script=None,
                 tx_dbm=-36, reply_dbm=-60, wifi=(1, 22), seed=1):
        self.rnd = random.Random(seed)
        sp = script or os.path.join(HERE, "..", "build", "world_script.txt")
        if not script:
            os.makedirs(os.path.dirname(sp), exist_ok=True)
            open(sp, "w").write("0 99999 aux 0\n")
        tr = subprocess.run([oracle_world, "5", ident, str(bind), str(callbacks), "1", "3", "-1", "0", "0", sp],
                            capture_output=True, text=True, check=True).stdout
        self.frames = []           # (t_us, ch, enhanced, addr, payload, dbm, kind)
        addr, ch, last_tx = None, None, None
        for l in tr.splitlines():
            w = l.split()
            if len(w) < 2:
                continue
            t = int(w[0])
            if w[1] == "TXADDR":
                addr = bytes(int(x, 16) for x in w[2:])
            elif w[1] == "RFCH":
                ch = int(w[2])
            elif w[1] == "TXE":
                pay = bytes(int(x, 16) for x in w[3:])
                last_tx = (t, ch, addr)
                self.frames.append((t, ch, True, addr, pay, tx_dbm, "tx"))
            elif w[1] == "RXR" and last_tx:
                pay = bytes(int(x, 16) for x in w[2:])
                self.frames.append((last_tx[0] + 489, last_tx[1], True, last_tx[2], pay, reply_dbm, "reply"))
        self.frames.sort()
        # loop the world seamlessly: a whole number of the driver's 120-packet sequences (flight only), so slot phase
        # and packet counters continue across the loop as they would on a transmitter that runs on
        seq = 120 * 3970
        if not bind:
            self.frames = [f for f in self.frames if f[0] < (self.frames[-1][0] // seq) * seq]
            self.period = (self.frames[-1][0] // seq + 1) * seq
        else:
            self.period = self.frames[-1][0] + 5000
        self.air = {}
        self.wifi = wifi
        self.tx_on = True

    def air_bits(self, f):
        k = (f[3], f[4], f[2])
        if k not in self.air:
            self.air[k] = PREAMBLE + xn297probe.encode(f[3], f[2], True, f[4])
        return self.air[k]

    def frames_between(self, t0, t1):
        """frames with start in [t0, t1) of the looping world (absolute emulator time)"""
        if not self.tx_on:
            return []
        out = []
        base = (t0 // self.period) * self.period
        while base < t1:
            for f in self.frames:
                ta = base + f[0]
                if t0 <= ta < t1:
                    out.append((ta,) + f[1:])
            base += self.period
        return out

    def level(self, f, ch):
        d = abs(f[1] - ch)
        return f[5] - 12 * d if d <= 3 else -127

    def rate_of(self, f):
        return 1000000                            # XN297 world: 1 Mbit/s

    def airtime_us(self, f):
        return int(8 * len(self.air_bits(f)) * 1e6 / self.rate_of(f))


def find_bits(hay: bytes, needle: bytes):
    """bit offset just after `needle` inside `hay` (any bit alignment), or None"""
    hb = int.from_bytes(hay, "big"); nb = int.from_bytes(needle, "big")
    H, N = 8 * len(hay), 8 * len(needle)
    mask = (1 << N) - 1
    for off in range(0, H - N + 1):
        if (hb >> (H - N - off)) & mask == nb:
            return off + N
    return None


def bits_after(hay: bytes, bitpos: int, nbytes: int, rnd):
    hb = int.from_bytes(hay, "big"); H = 8 * len(hay)
    out = bytearray()
    for i in range(nbytes):
        v = 0
        for j in range(8):
            p = bitpos + 8 * i + j
            bit = (hb >> (H - 1 - p)) & 1 if p < H else rnd.getrandbits(1)
            v = (v << 1) | bit
        out.append(v)
    return bytes(out)


class Emulator:
    def __init__(self, world: World, speed=20.0, seed=2):
        self.w = world
        self.speed = speed
        self.rnd = random.Random(seed)
        self.master, self.slave = os.openpty()
        self.port = os.ttyname(self.slave)
        self.stop_flag = threading.Event()
        self.job = None
        self.lock = threading.Lock()
        self.cfg = {"preset": "nrf1m", "rate": 1000000, "sync": None, "xn": None, "xaddr": None, "ch": 0, "rx": None,
                    "plan": (2400000, 1000)}
        self.t0 = time.monotonic()
        self.counters = {"tx": 0, "rx": 0, "err": 0}
        threading.Thread(target=self._serve, daemon=True).start()

    def now_us(self):
        return int((time.monotonic() - self.t0) * 1e6 * self.speed)

    def out(self, s):
        os.write(self.master, (s + "\r\n").encode())

    def _serve(self):
        buf = b""
        while not self.stop_flag.is_set():
            r = select.select([self.master], [], [], 0.02)[0]
            if r:
                try:
                    buf += os.read(self.master, 512)
                except OSError:
                    return
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    self.command(line.decode().strip())
            with self.lock:
                if self.job:
                    self.job()

    # ------------------------------------------------------------ commands
    def command(self, line):
        p = line.split()
        if not p:
            return
        c, a = p[0], p[1:]
        cf = self.cfg
        if c == "info":
            self.out("@ok bench=1 sniffer=13 dev=cc2652p phy=%s rate=%d ch=%d framing=%s esb=0 ack=0 pwr=0x7217 "
                     "trim=0 autotrim=off hposc=0 chip=cc2652p emulator=bench_emulator simulated=1"
                     % (cf["preset"], cf["rate"], cf["ch"], "xn297" if cf["xn"] else "raw"))   # identifies itself: never taken for the bench
        elif c == "preset":
            rates = {"nrf1m": 1000000, "nrf250k": 250000, "nrf2m": 2000000, "nrf2mble": 2000000, "xn250k": 250000,
                     "gfsk1m": 1000000, "dsm": 1000000}
            if a[0] not in rates and a[0] not in ("frskyd", "frskyx", "afhds2a", "flysky", "hubsan", "sfhss"):
                self.out("@err unknown preset"); return
            cf.update(preset=a[0], rate=rates.get(a[0], 250000), xn=None, sync=None)
            self.out("@ok preset=%s" % a[0])
        elif c == "phy":
            cf.update(preset="phy", rate=int(a[0])); self.out("@ok phy")
        elif c == "sync":
            sw = [bytes.fromhex(x) for x in a[:2]]
            if any(len(x) != len(sw[0]) or not 1 <= len(x) <= 4 for x in sw):
                self.out("@err sync: 1 to 4 bytes, alt of the same length"); return
            cf.update(sync=sw, xn=None); self.out("@ok sync=%s" % " ".join(a[:2]))
        elif c == "xn":
            cf.update(xn={"crc": a[0] == "1", "scr": a[1] == "1", "r250": a[2] == "1",
                          "enh": len(a) > 4 and a[4] == "1"}, rate=250000 if a[2] == "1" else 1000000)
            self.out("@ok xn297 rate=%s enhanced=%d" % ("250k" if a[2] == "1" else "1m", cf["xn"]["enh"]))
        elif c == "xaddr":
            cf["xaddr"] = bytes.fromhex(a[0]); self.out("@ok xaddr len=%d" % len(cf["xaddr"]))
        elif c == "ch":
            with self.lock:
                cf["ch"] = int(a[0])
            self.out("@ok ch=%d freq=%d" % (cf["ch"], cf["plan"][0] + cf["plan"][1] * cf["ch"]))
        elif c == "chplan":
            cf["plan"] = (int(a[0]) // 1000, int(a[1]) // 1000); self.out("@ok chplan")
        elif c == "stop":
            with self.lock:
                self.job = None
            self.out("@ok stop tx=0 rx=%d err=%d ok=%d nok=%d buf_full=0" % (
                self.counters["rx"], self.counters["err"], self.counters["rx"], self.counters["err"]))
            self.counters = {"tx": 0, "rx": 0, "err": 0}
        elif c == "rx":
            self._start_rx(int(a[0])); self.out("@ok rx len=%s" % a[0])
        elif c == "rxraw":
            if cf["sync"] is None:
                self.out("@err rxraw needs a sync word"); return
            self._start_raw(int(a[0]), int(a[1]) if len(a) > 1 else None); self.out("@ok rxraw len=%s" % a[0])
        elif c == "rssiscan":
            v = [int(x) for x in a] + [None] * 4
            self._rssiscan(v[0] or 0, v[1] if v[1] is not None else 83, v[2] or 200, v[3] or 70)
        elif c == "rssitrace":
            v = [int(x) for x in a] + [None] * 3
            self._rssitrace(v[0] or 1000, v[1] or 70, v[2] or 30)
        elif c in ("tx", "txp", "txraw", "txrxraw", "timing", "fasst", "sfhss", "tfhss", "fhtx", "ack", "pwr"):
            self.out("@err emulator: transmit commands not modelled")    # the adapter never sends them passively
        else:
            self.out("@ok")

    def off_of(self, ch):
        """receiver frequency of channel `ch` in the current plan, as MHz above 2400"""
        base, sp = self.cfg["plan"]
        return (base + sp * ch - 2400000) / 1000.0

    def _on_ch(self, f):
        return abs(f[1] - self.off_of(self.cfg["ch"])) <= 0.15 + self.w.rate_of(f) / 4e6

    def _rate_ok(self, f):
        r = self.w.rate_of(f)
        return abs(self.cfg["rate"] - r) <= 0.02 * r

    def _decodable(self, f):
        cf = self.cfg
        return f[2] is not None and self._rate_ok(f) and self._on_ch(f)     # framed rx: XN297 frames only

    def _start_rx(self, maxlen):
        cf = self.cfg
        state = {"t": self.now_us()}

        def job():
            t1 = self.now_us()
            if t1 - state["t"] < 2000:
                return
            for f in self.w.frames_between(state["t"], t1):
                if not self._decodable(f) or cf["xn"] is None or cf["xaddr"] is None:
                    continue
                if f[3] != cf["xaddr"] or not cf["xn"]["enh"] or len(f[4]) > maxlen:
                    continue
                bad = self.rnd.random() < 0.02
                self.counters["rx" if not bad else "err"] += 1
                pl = bytearray(f[4])
                if bad and pl:
                    pl[self.rnd.randrange(len(pl))] ^= 0x10
                self.out("@rx %d %d %s crc=%s rssi=%d foff=%d" % (f[0] & 0xFFFFFFFF, cf["ch"], pl.hex(), "bad" if bad else "ok",
                                                                   f[5] + self.rnd.randint(-1, 1),
                                                                   (-110 if f[6] == "tx" else -28) + self.rnd.randint(-5, 5)))
            state["t"] = t1
        with self.lock:
            self.job = job

    def _start_raw(self, n, cs_dbm):
        cf = self.cfg
        state = {"t": self.now_us()}
        sync = cf["sync"]

        def job():
            t1 = self.now_us()
            if t1 - state["t"] < 2000:
                return
            for f in self.w.frames_between(state["t"], t1):
                if not self._on_ch(f) or (cs_dbm and f[5] < -cs_dbm):
                    continue
                if not self._rate_ok(f):
                    continue                                   # wrong bit rate: no sync on these bits
                air = self.w.air_bits(f)
                ps = [p for p in (find_bits(air, sw) for sw in sync) if p is not None]
                if not ps:
                    continue
                pos = min(ps)
                self.out("@raw %d %d %s rssi=%d" % ((f[0] + pos) & 0xFFFFFFFF, cf["ch"],
                                                    bits_after(air, pos, n, self.rnd).hex(), f[5]))
            # false syncs on noise: about 2^-bits per bit time, capped
            span = t1 - state["t"]
            exp = min(20.0, span * len(sync) * (2.0 ** -(8 * len(sync[0]))) * (0.05 if cs_dbm else 1.0))
            for _ in range(int(exp) + (1 if self.rnd.random() < exp - int(exp) else 0)):
                self.out("@raw %d %d %s rssi=%d" % ((state["t"] + self.rnd.randrange(max(1, span))) & 0xFFFFFFFF, cf["ch"],
                                                    bytes(self.rnd.getrandbits(8) for _ in range(n)).hex(), -95))
            state["t"] = t1
        with self.lock:
            self.job = job

    def _noise_busy(self, ch):
        lo, hi = self.w.wifi
        return (0.08, -72) if lo <= ch <= hi else (0.0, -100)

    def _rssiscan(self, first, last, ms, dbm):
        self.out("@ok rssiscan %d..%d %d ms" % (first, last, ms))
        for ch in range(first, last + 1):
            t0 = self.now_us(); dur = ms * 1000
            fr = self.w.frames_between(t0, t0 + dur)
            win = dur // 128
            busy, mx = 0, -110
            hits = set()
            for f in fr:
                lv = self.w.level(f, self.off_of(ch))
                if lv >= -dbm:
                    for k in range((f[0] - t0) // 128, (f[0] - t0 + self.w.airtime_us(f)) // 128 + 1):
                        hits.add(k)
                    mx = max(mx, lv)
            nb, nlv = self._noise_busy(round(self.off_of(ch)))
            if nb:
                extra = int(win * nb * (0.5 + self.rnd.random()))
                hits |= set(self.rnd.sample(range(win), min(win, extra)))
                mx = max(mx, nlv + self.rnd.randint(-4, 4))
            busy = len([h for h in hits if 0 <= h < win])
            self.out("@rssi %d %d busy=%d/%d max=%d" % (ch, int(2400 + self.off_of(ch)), busy, win, mx))
            time.sleep(ms / 1000 / self.speed)
        self.out("@end rssiscan")

    def _rssitrace(self, ms, dbm, gap):
        t0 = self.now_us()
        self.out("@ok rssitrace t0=%d" % (t0 & 0xFFFFFFFF))
        off = self.off_of(self.cfg["ch"])
        fr = [f for f in self.w.frames_between(t0, t0 + ms * 1000) if self.w.level(f, off) >= -dbm]
        for f in fr:
            self.out("@burst %d %d max=%d" % (f[0] - t0, self.w.airtime_us(f) + 6, self.w.level(f, off)))
        time.sleep(ms / 1000 / self.speed)
        self.out("@end rssitrace bursts=%d lost=0 open=0 samples=%d sample_us=13" % (len(fr), ms * 77))

    def close(self):
        self.stop_flag.set()
