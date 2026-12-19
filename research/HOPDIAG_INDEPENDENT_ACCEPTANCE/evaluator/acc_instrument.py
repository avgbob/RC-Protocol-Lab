"""Independent air-timeline instrument for the acceptance suite (emulator/simulated). ZERO hopdiag-ng imports.

Answers the receive-only request vocabulary of the MPM-v2-style bench (rxraw / rssiscan / rssitrace) from a fixture's
air timeline, with its own correlator physics:
  * the air is a hard-decision baseband sample stream at 2 Msample/s per frame; demodulating at a requested rate R
    samples it every 2e6/R samples (mid-symbol). At the wrong rate the bits are garbled, as on a real receiver;
  * a capture exists only where the configured sync (or its alternative) occurs in the demodulated bits; the instrument
    returns the requested number of bytes after the sync, padded with deterministic noise after the frame ends;
  * frames below the requested level threshold are not reported; energy surveys report the busy fraction and the peak
    level per 1 MHz channel (30 dB/MHz adjacent-channel roll-off), the noise floor elsewhere;
  * the DECLARED envelope (rates, sync length, channels, request kinds) is enforced: a request outside it is REFUSED
    with an 'instrument limit' note; an operator phase absent from the recording is a CORPUS GAP, never 'nothing on air'.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import random

RATE_PRESET = {250_000: "nrf250k", 1_000_000: "nrf1m", 2_000_000: "nrf2m"}


def setup_lines(req):
    r = req.get("rate", 1_000_000)
    pre = ["preset %s" % RATE_PRESET[r]] if r in RATE_PRESET else ["preset nrf1m", "phy %d %d 89" % (r, r // 2)]
    k = req["kind"]
    if k == "rssiscan":
        return pre + ["chplan 2400000000 1000000", "rssiscan %d %d %d %d" % (req["first"], req["last"], req["ms"], -req["min_dbm"])]
    if k == "rssitrace":
        return pre + ["ch %d" % req["ch"], "rssitrace %d %d %d" % (req["ms"], -req["min_dbm"], req.get("gap", 30))]
    if k == "rxraw":
        return pre + ["ch %d" % req["ch"], "sync %s%s" % (req["sync"], " " + req["alt"] if req.get("alt") else ""),
                      "rxraw %d %d" % (req["len"], -req.get("min_dbm", -75))]
    return pre + [k]


def _hexbits(h):
    return "".join(format(int(h[i:i + 2], 16), "08b") for i in range(0, len(h), 2))


def _bits_to_hex(b):
    return "".join("%02x" % int(b[i:i + 8], 2) for i in range(0, len(b) - 7, 8))


class AirInstrument:
    live = False
    virtual_time = True

    def __init__(self, path, envelope, fid):
        doc = json.loads(gzip.open(path, "rb").read())
        self.sr = doc["sample_rate"]
        self.dur = doc["phase_duration_us"]
        self.noise = doc["noise_floor_dbm"]
        self.phases = {ph: sorted(fr, key=lambda f: f[0]) for ph, fr in doc["phases"].items()}
        self.env = envelope
        self.fid = fid
        self.id = "acc-air-emulator"
        self.phase = None
        self.family_sync = False
        self._cache = {}
        self.log = []

    def _samples(self, f):
        key = (f[0], f[1], f[3])
        s = self._cache.get(key)
        if s is None:
            s = _hexbits(f[4])[:f[3]]
            self._cache[key] = s
        return s

    def _refuse(self, req, why):
        return {"outcome": "refused", "lines": [], "note": "instrument limit: " + why, "setup": setup_lines(req), "served_by": [["acc-air", self.fid]]}

    def _rng(self, *parts):
        return random.Random(hashlib.sha256(("|".join(map(str, (self.fid,) + parts))).encode()).hexdigest())

    def acquire(self, req):
        k = req["kind"]
        self.log.append({"phase": self.phase, "kind": k, "rate": req.get("rate"), "ch": req.get("ch")})
        if k not in self.env.get("kinds", []):
            return self._refuse(req, "request kind %s is not offered by this instrument" % k)
        if req.get("rate") is not None and req["rate"] not in self.env["rates_bps"]:
            return self._refuse(req, "rate %d bit/s is outside the declared envelope (max %d bit/s)" % (req["rate"], max(self.env["rates_bps"])))
        lo, hi = self.env["channels"]
        for c in [req.get("ch"), req.get("first"), req.get("last")]:
            if c is not None and not lo <= c <= hi:
                return self._refuse(req, "channel %d is outside %d..%d" % (c, lo, hi))
        if k == "rxraw":
            for s in (req.get("sync"), req.get("alt")):
                if s and 4 * len(s) > self.env["max_sync_bits"]:
                    return self._refuse(req, "sync of %d bits exceeds the %d-bit correlator" % (4 * len(s), self.env["max_sync_bits"]))
        if self.phase not in self.phases:
            return {"outcome": "corpus_gap", "lines": [], "note": "operator phase %s is not in this recording" % self.phase,
                    "setup": setup_lines(req), "served_by": []}
        frames = self.phases[self.phase]
        if k == "rssiscan":
            return self._scan(req, frames)
        if k == "rssitrace":
            return self._trace(req, frames)
        return self._rxraw(req, frames)

    def _scan(self, req, frames):
        busy, peak = {}, {}
        for f in frames:
            air = f[3] * 1e6 / self.sr
            busy[f[1]] = busy.get(f[1], 0.0) + air
            for d in (-1, 0, 1):
                c = f[1] + d
                peak[c] = max(peak.get(c, -200), f[2] - 30 * abs(d))
        lines = []
        for c in range(req["first"], req["last"] + 1):
            j = int(hashlib.sha256(("%s|%s|%d|%d" % (self.fid, self.phase, c, req["ms"])).encode()).hexdigest()[:2], 16) % 5
            mx = max(peak.get(c, -200), self.noise + j)
            b = min(1000, int(round(1000 * busy.get(c, 0.0) / self.dur)))
            lines.append("@rssi %d %d busy=%d/1000 max=%d" % (c, 2400 + c, b, mx))
        return {"outcome": "completed", "lines": lines + ["@end rssiscan"], "note": None, "setup": setup_lines(req),
                "served_by": [["acc-air", self.fid]]}

    def _trace(self, req, frames):
        lines = ["@burst %d %d max=%d" % (f[0], int(round(f[3] * 1e6 / self.sr)), f[2]) for f in frames
                 if f[1] == req["ch"] and f[0] < req["ms"] * 1000 and f[2] >= req["min_dbm"]][:2000]
        return {"outcome": "completed", "lines": lines + ["@end rssitrace"], "note": None, "setup": setup_lines(req),
                "served_by": [["acc-air", self.fid]], "trace_ms": req["ms"]}

    def _rxraw(self, req, frames):
        rate = req["rate"]
        sps = self.sr // rate
        want = _hexbits(req["sync"])
        alt = _hexbits(req["alt"]) if req.get("alt") else None
        nbits = 8 * req["len"]
        t_end = req.get("seconds", 2.0) * 1e6
        out = []
        for f in frames:
            if f[0] > t_end:
                break
            if f[1] != req["ch"] or f[2] < req.get("min_dbm", -75):
                continue
            s = self._samples(f)
            bits = s[sps // 2::sps] if sps >= 1 else s
            p = bits.find(want)
            used = want
            if alt:
                pa = bits.find(alt)
                if pa >= 0 and (p < 0 or pa < p):
                    p, used = pa, alt
            if p < 0:
                continue
            a = p + len(used)
            tail = bits[a:a + nbits]
            if len(tail) < nbits:
                r = self._rng(self.phase, f[0], rate, req["len"])
                tail += "".join(str(r.getrandbits(1)) for _ in range(nbits - len(tail)))
            out.append("@raw %d %d %s rssi=%d" % ((f[0] + a * 1_000_000 // rate) & 0xFFFFFFFF, f[1], _bits_to_hex(tail), f[2]))
        return {"outcome": "completed", "lines": out, "note": None, "setup": setup_lines(req), "served_by": [["acc-air", self.fid]]}
