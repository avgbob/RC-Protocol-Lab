"""Instrument back-ends for the passive discovery engine (receive-only).

All of them take one acquisition REQUEST and return verbatim instrument lines:

  {"kind": "rxraw",     "rate": 250000, "ch": 52, "sync": "e7e7e7e7", "alt": None, "len": 32, "min_dbm": -75, "seconds": 4}
  {"kind": "rssiscan",  "rate": 1000000, "first": 0, "last": 83, "ms": 150, "min_dbm": -70}
  {"kind": "rssitrace", "rate": 1000000, "ch": 50, "ms": 3000, "min_dbm": -70, "gap": 30}

  LiveInstrument    the real mpm-v2 bench through the existing adapter (host/instruments/mpmv2_bench_adapter.py)
  ReplayInstrument  the acceptance corpus: answers from recorded acquisitions of the same operator phase, rate and
                    channel. A different sync word / length is RE-SYNCHRONISED from the recorded bits (the recorded
                    sync + captured bits are the air bits the correlator saw), never invented; what the recording
                    cannot answer is a CORPUS GAP, reported as such and never treated as "nothing on air".
  SynthInstrument   a simulated air timeline (held-out synthetic transmitters for the unseen-transmitter test)

Only receive commands are ever produced (rxraw / rssiscan / rssitrace / preset / phy / ch / sync / stop / info)."""
from __future__ import annotations

import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "blindrf"), os.path.join(HERE, "..", "instruments")]
import corpus as cp  # noqa: E402

RATE_PRESET = {250_000: "nrf250k", 1_000_000: "nrf1m", 2_000_000: "nrf2m"}
RECEIVE_ONLY = ("stop", "info", "preset", "phy", "ch", "sync", "rxraw", "rssiscan", "rssitrace", "chplan")


def setup_lines(req):
    """request -> bench command lines (the last one starts the capture)"""
    r = req["rate"]
    pre = ["preset %s" % RATE_PRESET[r]] if r in RATE_PRESET else ["preset nrf1m", "phy %d %d 89" % (r, r // 2)]
    k = req["kind"]
    if k == "rssiscan":
        return pre + ["chplan 2400000000 1000000",
                      "rssiscan %d %d %d %d" % (req["first"], req["last"], req["ms"], -req["min_dbm"])]
    if k == "rssitrace":
        return pre + ["ch %d" % req["ch"], "rssitrace %d %d %d" % (req["ms"], -req["min_dbm"], req.get("gap", 30))]
    if k == "rxraw":
        s = "sync %s" % req["sync"] + (" %s" % req["alt"] if req.get("alt") else "")
        return pre + ["ch %d" % req["ch"], s, "rxraw %d %d" % (req["len"], -req["min_dbm"])]
    raise ValueError(k)


def _bits(h):
    return [(int(h[i:i + 2], 16) >> (7 - j)) & 1 for i in range(0, len(h), 2) for j in range(8)]


def _hex(bits):
    return "".join("%02x" % int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) - 7, 8))


def _find(hay, needle, start=0):
    n = len(needle)
    for i in range(start, len(hay) - n + 1):
        if hay[i:i + n] == needle:
            return i
    return -1


class ReplayInstrument:
    """Corpus-backed instrument. `phase` is set by the replay operator (what the operator declared they did)."""

    def __init__(self, corpus_root, caps=None, inst_id="replay0"):
        self.id = inst_id
        self.man, self.segs = cp.load_corpus(corpus_root)
        self.phase = None
        self.caps = caps or {}
        self.used = {}          # (source, segment) -> number of requests it served (provenance)

    def _match(self, req, kind):
        out = []
        for s in self.segs:
            c = s.config
            if s.kind != kind or c.get("refused") or c.get("state") != self.phase:
                continue
            if kind in ("rxraw", "rssitrace") and (c.get("ch") != req["ch"] or c.get("rate") != req["rate"]):
                continue
            out.append(s)
        return out

    def acquire(self, req):
        k = req["kind"]
        if k == "rxraw":
            return self._rxraw(req)
        if k == "rssiscan":
            return self._rssiscan(req)
        if k == "rssitrace":
            return self._rssitrace(req)
        raise ValueError(k)

    def _gap(self, req, why):
        return {"outcome": "corpus_gap", "lines": [], "note": why, "setup": setup_lines(req), "served_by": []}

    def _rxraw(self, req):
        segs = self._match(req, "rxraw")
        if not segs:
            return self._gap(req, "no recorded raw capture at %d bit/s on ch %d in phase %s"
                             % (req["rate"], req["ch"], self.phase))
        # prefer recordings made exactly as requested (same sync, enough length): re-synchronisation only when needed
        def pref(s):
            w = s.command.split()
            n = int(w[1]) if len(w) > 1 else 0
            return ((s.config.get("sync") or "") != req["sync"].lower(), n < req["len"], abs(n - req["len"]),
                    -len(s.events))
        segs = sorted(segs, key=pref)
        want = _bits(req["sync"])
        alt = _bits(req["alt"]) if req.get("alt") else None
        out, served, dropped_short, below, span_used, unmatch = [], [], 0, 0, 0.0, 0
        rec_thr = []
        for s in segs:
            c = s.config
            rec_sync = _bits(c["sync"]) if c.get("sync") else []
            thr = s.command.split()
            rec_thr.append(-int(thr[2]) if len(thr) > 2 else -100)
            t_first, n_here = None, 0
            for e in s.events:
                p = e.split()
                if p[0] != "@raw" or len(p) < 4:
                    continue
                t, data = int(p[1]), p[3]
                rssi = int(p[4][5:]) if len(p) > 4 and p[4].startswith("rssi=") else None
                if rssi is not None and rssi < req["min_dbm"]:
                    below += 1
                    continue
                if t_first is None:
                    t_first = t
                if (t - t_first) / 1e6 > req["seconds"] - span_used:
                    break
                win = rec_sync + _bits(data)
                pos, used = _find(win, want), want
                if alt is not None:
                    pa = _find(win, alt)
                    if pa >= 0 and (pos < 0 or pa < pos):
                        pos, used = pa, alt
                if pos < 0:
                    unmatch += 1    # the requested sync does not occur inside the recorded window
                    continue
                a = pos + len(used)
                if len(win) - a < 8 * req["len"]:
                    dropped_short += 1
                    continue
                dt = round((a - len(rec_sync)) * 1e6 / req["rate"])       # sync-detect moves with the match end
                out.append("@raw %d %d %s rssi=%s" % ((t + dt) & 0xFFFFFFFF, req["ch"], _hex(win[a:a + 8 * req["len"]]),
                                                       rssi if rssi is not None else -100))
                n_here += 1
            if n_here:
                served.append([s.source, s.index])
                self.used[(s.source, s.index)] = self.used.get((s.source, s.index), 0) + 1
                span_used += (int(out[-1].split()[1]) - t_first) / 1e6 if t_first is not None else 0
            if span_used >= req["seconds"]:
                break
        notes = []
        if dropped_short:
            notes.append("%d recorded frames too short for %d bytes after this sync (recording window)"
                         % (dropped_short, req["len"]))
        if min(rec_thr) > req["min_dbm"]:
            notes.append("recording threshold %d dBm is above the requested %d dBm" % (min(rec_thr), req["min_dbm"]))
        if unmatch and not out and segs[0].config.get("sync"):
            # recorded with a different (e.g. one-bit-shifted) sync: the requested pattern starts before the recorded
            # window, so whether it matched is unknowable from the recording (a live bench would answer it)
            notes.append("%d recorded frames: the requested sync is not inside the recorded window (window starts "
                         "inside the pattern); a shorter sync can be answered" % unmatch)
            return {**self._gap(req, "; ".join(notes)), "served_by": served}
        if not out and dropped_short:
            return {**self._gap(req, "; ".join(notes)), "served_by": served}
        return {"outcome": "completed", "lines": out, "note": "; ".join(notes) or None, "setup": setup_lines(req),
                "served_by": served, "replay": {"resynchronised": True}}

    def _rssiscan(self, req):
        segs = self._match(req, "rssiscan")
        # prefer recordings made with the requested dwell and threshold, then the closest dwell
        def dist(s):
            w = s.command.split()
            ms, dbm = (int(w[3]), -int(w[4])) if len(w) > 4 else (0, 0)
            return (dbm != req["min_dbm"], abs(ms - req["ms"]))
        segs = sorted(segs, key=dist)
        got = {}
        served = []
        for s in segs:
            for e in s.events:
                p = e.split()
                if p[0] == "@rssi" and req["first"] <= int(p[1]) <= req["last"] and int(p[1]) not in got:
                    got[int(p[1])] = e
                    if [s.source, s.index] not in served:
                        served.append([s.source, s.index])
        if not got:
            return self._gap(req, "no recorded energy survey in phase %s" % self.phase)
        miss = [c for c in range(req["first"], req["last"] + 1) if c not in got]
        return {"outcome": "completed", "lines": [got[c] for c in sorted(got)] + ["@end rssiscan"],
                "note": ("channels not in the recording: %s" % miss) if miss else None,
                "setup": setup_lines(req), "served_by": served}

    def _rssitrace(self, req):
        segs = self._match(req, "rssitrace")
        if not segs:
            return self._gap(req, "no recorded energy trace on ch %d in phase %s" % (req["ch"], self.phase))
        s = max(segs, key=lambda x: len(x.events))
        return {"outcome": "completed", "lines": [e for e in s.events if e.startswith("@burst")] + ["@end rssitrace"],
                "note": None, "setup": setup_lines(req), "served_by": [[s.source, s.index]],
                "trace_ms": int(s.command.split()[1])}


class LiveInstrument:
    """the real bench (mpm-v2, unmodified) through the existing adapter; receive commands only"""

    def __init__(self, adapter_inst):
        self.b = adapter_inst
        self.id = getattr(adapter_inst, "id", "dongle0")
        self.phase = None
        self.live = True                 # operator actions can happen while a capture runs

    def acquire(self, req):
        setup = setup_lines(req)
        for l in setup:
            if l.split()[0] not in RECEIVE_ONLY:
                raise RuntimeError("refusing non-receive command %r" % l)
        rec = {"setup": setup, "replies": [], "served_by": [["live", self.id]]}
        lines = []
        try:
            try:
                self.b.cmd("stop")
            except Exception:
                pass
            time.sleep(0.05)
            q = getattr(getattr(self.b, "b", None), "events", None)      # drop lines left from the previous capture
            while q is not None:
                try:
                    q.get_nowait()
                except Exception:
                    break
            for l in setup[:-1]:
                rec["replies"].append([l, self.b.cmd(l)])
            rec["readback"] = self.b.cmd("info")
            rec["replies"].append([setup[-1], self.b.cmd(setup[-1])])
            secs = req.get("seconds") or (req.get("ms", 1000) / 1000.0 * (req.get("last", 0) - req.get("first", 0) + 1)
                                          if req["kind"] == "rssiscan" else req.get("ms", 1000) / 1000.0) + 2
            stale = 0
            for ev in self.b.events(secs):
                p = ev.line.split()
                # a raw/rx line reports the channel it was received on: a line for another channel is a late line
                # of the previous capture, never data of this one
                if req["kind"] == "rxraw" and len(p) > 2 and p[0] == "@raw" and p[2].isdigit() and int(p[2]) != req["ch"]:
                    stale += 1
                    continue
                lines.append(ev.line)
                if ev.line.startswith("@end"):
                    break
            if stale:
                rec["note"] = "%d late lines of the previous capture dropped" % stale
            rec["outcome"] = "completed"
        except Exception as e:
            rec["outcome"] = "refused" if "@err" in str(e) else "device_error"
            rec["note"] = str(e)
        finally:
            try:
                self.b.cmd("stop")
            except Exception:
                pass
        rec["lines"] = lines
        return rec


class SynthInstrument:
    """Simulated bench over an air timeline: frames (t_us, ch, rate, air_bits, dbm, phase). Physical correlator:
    a capture exists only where the configured sync occurs in the air bits at the configured rate."""

    def __init__(self, world, seed=7, noise_dbm=-95):
        self.w = world
        self.id = "synth0"
        self.phase = None
        self.rnd = random.Random(seed)
        self.noise = noise_dbm

    def acquire(self, req):
        k = req["kind"]
        frames = [f for f in self.w.frames(self.phase)]
        if k == "rssiscan":
            lines = []
            for c in range(req["first"], req["last"] + 1):
                hits = [f for f in frames if abs(f[1] - c) <= 1]
                mx = max([f[4] - 30 * abs(f[1] - c) for f in hits], default=self.noise + self.rnd.randint(0, 6))
                busy = sum(1 for f in hits if f[1] == c)
                lines.append("@rssi %d %d busy=%d/1000 max=%d" % (c, 2400 + c, min(1000, busy), mx))
            return {"outcome": "completed", "lines": lines + ["@end rssiscan"], "setup": setup_lines(req),
                    "served_by": [["synth", self.w.name]]}
        if k == "rssitrace":
            lines = ["@burst %d %d max=%d" % (f[0] % 10_000_000, len(f[3]) * 1e6 // f[2], f[4])
                     for f in frames if f[1] == req["ch"] and f[0] < req["ms"] * 1000][:2000]
            return {"outcome": "completed", "lines": lines + ["@end rssitrace"], "setup": setup_lines(req),
                    "served_by": [["synth", self.w.name]], "trace_ms": req["ms"]}
        want = _bits(req["sync"])
        out = []
        t_end = req["seconds"] * 1e6
        for f in frames:
            if f[0] > t_end:
                break
            if f[1] != req["ch"] or f[4] < req["min_dbm"]:
                continue
            if f[2] != req["rate"]:
                if self.rnd.random() < 0.05:      # wrong rate: occasional noise sync
                    out.append("@raw %d %d %s rssi=%d" % (f[0], f[1], "%0*x" % (2 * req["len"], self.rnd.getrandbits(8 * req["len"])), f[4]))
                continue
            p = _find(list(f[3]), want)
            if p < 0:
                continue
            a = p + len(want)
            tail = list(f[3][a:a + 8 * req["len"]])
            tail += [self.rnd.getrandbits(1) for _ in range(8 * req["len"] - len(tail))]   # after the frame: noise
            out.append("@raw %d %d %s rssi=%d" % (f[0] + a * 1e6 // f[2], f[1], _hex(tail), f[4]))
        return {"outcome": "completed", "lines": out, "setup": setup_lines(req), "served_by": [["synth", self.w.name]]}
