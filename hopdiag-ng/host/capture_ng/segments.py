"""Capture boundaries in module time (HOPDIAG-NG M1 stage 2, fixes capture defects 2 and 3).

A capture is no longer "whatever lines the host read between two host events". The reader stores everything; a capture
is a set of device-time intervals cut out of that store afterwards:

    pre_action  [now - u - pre_s, now - u)      the steady state before the request (the rest position)
    boundary    [now - u, now + u + reaction_s)  excluded: the host event's position on the module clock is only known
                                                 to within u, and the operator needs time to react
    action      [now + u + reaction_s, + action_s)
    tail        [action end, + tail_s)          optional: the release after the action

`now` is the host time when the action prompt (NOW) was shown, mapped to module time with the epoch's ClockMap, and u is
that mapping's uncertainty (residual + transport latency bound + drift over the distance to the nearest anchor). A frame
belongs to a segment only by its module timestamp: a frame read late because the host was busy still lands where it was
on the air, and a frame that was on the air before NOW can never be in the action segment, whenever it was read.

Every segment carries its evidence state:
  * coverage   share of the interval during which the receiver was actually running (rxraw acknowledged .. stop sent),
  * loss       cumulative module counters (usbdrop, drop, ovf) from the reports that bracket the interval, and whether a
               disconnect or a partial line falls inside it,
  * delays     how long its lines waited between the radio and the host (a large value means the host was not reading
               and the module's 2 KB ring may have overflowed),
  * ring bound the most bytes that can have been queued in the module at any moment of the interval: lines already on
               the air and not yet read by the host. The module drops a line only when its 2048-byte ring is full, and a
               dropped line is never in that set, so a bound below the ring size proves that no line of the interval
               was dropped even when the loss counters are not bracketed tightly (the host-side queue is counted too,
               which only makes the bound larger, i.e. conservative),
  * complete   whether the store already holds what the module could still deliver for the interval (the reader has
               read past the interval's end plus the latency bound).
The verdict (verdict.py) decides what these mean for the recording; this module only measures."""
from __future__ import annotations

import re

from clock import ClockMap, unwrap  # noqa: E402  (capture_ng is on sys.path for its users)

RAW_RE = re.compile(r"^@raw (\d+) (\d+) ([0-9a-fA-F]*)(.*)$")
COUNTER_RE = re.compile(r"\b(usbdrop|drop|ovf)=(\d+)")


def parse_raw(text):
    """@raw line -> (device_us_32, channel, hex, extra fields dict) or None (kept as malformed evidence by callers)"""
    m = RAW_RE.match(text)
    if not m:
        return None
    extra = dict(kv.split("=", 1) for kv in m.group(4).split() if "=" in kv)
    return int(m.group(1)), int(m.group(2)), m.group(3).lower(), extra


class Timeline:
    """the store, organised by connection epoch on the module clock"""

    def __init__(self, store, latency_bound_s=0.005, drift_bound_ppm=200.0, window_s=2.0, ring_bytes=2048):
        self.store = store
        self.ring_bytes = ring_bytes
        self.recs = store.records() if hasattr(store, "records") else list(store)
        self.frames = {}          # epoch -> list of frame dicts sorted by device time
        self.malformed = []
        self.bad_bytes = []
        self.discontinuities = []
        self.partials = []
        self.links = []
        self.counters = {}        # epoch -> [(host_t, {usbdrop, drop, ovf}, seq)]
        self.running = {}         # epoch -> [(host_start, host_end or None)]
        self.marks = [r for r in self.recs if r["kind"] == "mark"]
        self.last_host = {}       # epoch -> host time of the last stored record of that epoch
        by_ep = {}
        for r in self.recs:
            ep = r["epoch"]
            self.last_host[ep] = max(self.last_host.get(ep, r["host_t"]), r["host_t"])
            if r["kind"] == "partial":
                self.partials.append(r)
            elif r["kind"] == "link":
                self.links.append(r)
            elif r["kind"] == "line":
                if r.get("bad_bytes"):
                    self.bad_bytes.append(r)
                lk = r.get("lk")
                if lk == "raw":
                    p = parse_raw(r["text"])
                    if p is None:
                        self.malformed.append(r)
                        continue
                    by_ep.setdefault(ep, []).append((r, p))
                elif lk in ("reply_ok", "reply_err"):
                    c = dict((k, int(v)) for k, v in COUNTER_RE.findall(r["text"]))
                    if c:
                        self.counters.setdefault(ep, []).append((r["host_t"], c, r["seq"]))
                    if r["text"].startswith("@ok rxraw"):
                        self.running.setdefault(ep, []).append([r["host_t"], None])
                    elif r["text"].startswith("@ok stop"):
                        self._stop(ep, r["host_t"])
            elif r["kind"] == "sent" and r["text"].strip() == "stop":
                self._stop(ep, r["host_t"])
        self.clocks = {}
        for ep, items in by_ep.items():
            us = unwrap([(p[0], r["host_t"]) for r, p in items])
            for (prev_r, _), (next_r, _), prev_u, next_u in zip(items, items[1:], us, us[1:]):
                if next_u < prev_u:
                    self.discontinuities.append({"epoch": ep, "host_t": next_r["host_t"],
                                                 "seq": next_r["seq"], "jump_us": next_u - prev_u})
            fr = []
            for (r, p), u in zip(items, us):
                fr.append({"seq": r["seq"], "epoch": ep, "host_t": r["host_t"], "dev_us": u, "dev32": p[0], "ch": p[1],
                           "hex": p[2], "rpd": p[3].get("rpd"), "text": r["text"]})
            self.clocks[ep] = ClockMap([(f["dev_us"], f["host_t"]) for f in fr], window_s=window_s,
                                       latency_bound_s=latency_bound_s, drift_bound_ppm=drift_bound_ppm)
            fr.sort(key=lambda f: (f["dev_us"], f["seq"]))
            self.frames[ep] = fr
        self._devs = {ep: [f["dev_us"] for f in fr] for ep, fr in self.frames.items()}

    def _stop(self, ep, host_t):
        runs = self.running.get(ep, [])
        if runs and runs[-1][1] is None:
            runs[-1][1] = host_t

    def epoch_at(self, host_t):
        """the connection epoch that was current at a host time"""
        ep = 0
        for r in self.recs:
            if r["host_t"] > host_t:
                break
            ep = r["epoch"]
        return ep

    # ------------------------------------------------------------------ queries
    def frames_between(self, ep, dev_lo, dev_hi, ch=None):
        import bisect
        d = self._devs.get(ep, [])
        i = bisect.bisect_left(d, dev_lo)
        j = bisect.bisect_left(d, dev_hi)
        fr = self.frames.get(ep, [])[i:j]
        return [f for f in fr if ch is None or f["ch"] == ch]

    def coverage(self, ep, dev_lo, dev_hi):
        """share of [dev_lo, dev_hi) during which the receiver was running (from acknowledged rxraw to stop)"""
        cm = self.clocks.get(ep)
        if cm is None or dev_hi <= dev_lo:
            return 0.0
        tot = 0.0
        for h0, h1 in self.running.get(ep, []):
            d0 = cm.dev_of(h0)[0]
            d1 = cm.dev_of(h1)[0] if h1 is not None else None
            if d0 is None:
                continue
            if d1 is None:                       # still running: up to what the reader has stored so far
                d1 = cm.dev_of(self.last_host.get(ep, h0))[0] or d0
            lo, hi = max(dev_lo, d0), min(dev_hi, d1)
            if hi > lo:
                tot += hi - lo
        return min(1.0, tot / (dev_hi - dev_lo))

    def loss(self, ep, host_lo, host_hi):
        """module loss counters bracketing a host interval: the last report at or before host_lo and the first at or
        after host_hi. bracketed=False when no report closes the interval (loss unknown, not zero)."""
        reps = self.counters.get(ep, [])
        out = {}
        spans = []
        for k in ("usbdrop", "drop", "ovf"):          # each counter from the nearest reports that carry it
            before = [c for c in reps if c[0] <= host_lo and k in c[1]]
            after = [c for c in reps if c[0] >= host_hi and k in c[1]]
            if before and after:
                out[k] = after[0][1][k] - before[-1][1][k]
                spans.append(after[0][0] - before[-1][0])
        out["bracketed"] = "usbdrop" in out
        if spans:
            out["report_span_s"] = round(max(spans), 3)
        out["disconnects"] = sum(1 for l in self.links if l.get("event") == "disconnected" and host_lo <= l["host_t"] <= host_hi)
        out["partials"] = sum(1 for p in self.partials if host_lo <= p["host_t"] <= host_hi)
        out["malformed_records"] = sum(1 for p in self.malformed if p["epoch"] == ep and host_lo <= p["host_t"] <= host_hi)
        out["bad_byte_records"] = sum(1 for p in self.bad_bytes if p["epoch"] == ep and host_lo <= p["host_t"] <= host_hi)
        out["timestamp_discontinuities"] = sum(1 for p in self.discontinuities if p["epoch"] == ep and host_lo <= p["host_t"] <= host_hi)
        out["host_drops"] = None  # the serial protocol has no host-side sequence number or driver overrun counter
        out["epoch_changed"] = any(r["epoch"] != ep for r in self.recs if host_lo <= r["host_t"] <= host_hi and r["kind"] == "line")
        return out

    def ring_bound(self, ep, dev_lo, dev_hi):
        """largest number of bytes on the air before a moment of [dev_lo, dev_hi) and read by the host after it"""
        cm = self.clocks.get(ep)
        fr = self.frames.get(ep, [])
        if cm is None or not fr:
            return 0
        lo_ix = self.frames_between(ep, -1 << 62, dev_lo)
        # only lines that were still unread at dev_lo matter from before the interval
        events = []
        h_lo = cm.host_of(dev_lo)
        for f in lo_ix:
            if f["host_t"] > h_lo:
                events.append((dev_lo, +len(f["text"]) + 1))
                events.append((self._dev_read(cm, f), -len(f["text"]) - 1))
        for f in self.frames_between(ep, dev_lo, dev_hi):
            events.append((f["dev_us"], +len(f["text"]) + 1))
            events.append((self._dev_read(cm, f), -len(f["text"]) - 1))
        events.sort(key=lambda e: (e[0], e[1]))      # removals before additions at the same instant
        cur = best = 0
        for d, b in events:
            cur += b
            if d < dev_hi:
                best = max(best, cur)
        return best

    @staticmethod
    def _dev_read(cm, f):
        """module time at which the host had read a line (never before the line was on the air)"""
        return max(f["dev_us"], int(round((f["host_t"] - cm.a) / (1.0 + cm.b) * 1e6)))

    # ------------------------------------------------------------------ captures
    def capture(self, now_host, action_s, pre_s=2.0, reaction_s=0.0, tail_s=0.0, ch=None, ep=None):
        """cut the segments of one guided step; now_host = host time the action prompt was shown"""
        ep = ep if ep is not None else self.epoch_at(now_host)
        cm = self.clocks.get(ep)
        if cm is None:
            return {"ok": False, "why": "no module timestamps in this connection epoch", "epoch": ep}
        now_dev, u = cm.dev_of(now_host)
        if now_dev is None:
            return {"ok": False, "why": "no module timestamps near the prompt: cannot place it on the module clock", "epoch": ep}
        uu = int(round(u * 1e6))
        bounds = {
            "pre_action": (now_dev - uu - int(pre_s * 1e6), now_dev - uu),
            "boundary": (now_dev - uu, now_dev + uu + int(reaction_s * 1e6)),
        }
        a0 = bounds["boundary"][1]
        bounds["action"] = (a0, a0 + int(action_s * 1e6))
        if tail_s:
            bounds["tail"] = (bounds["action"][1], bounds["action"][1] + int(tail_s * 1e6))
        segs = {}
        for name, (d0, d1) in bounds.items():
            fr = self.frames_between(ep, d0, d1, ch)
            h0, h1 = cm.host_of(d0), cm.host_of(d1)
            delays = [cm.delay_of(f["dev_us"], f["host_t"]) for f in fr]
            segs[name] = {
                "dev_start": d0, "dev_end": d1, "host_start": h0, "host_end": h1,
                "frames": fr, "n": len(fr),
                "rf_span_s": round((fr[-1]["dev_us"] - fr[0]["dev_us"]) / 1e6, 4) if fr else 0.0,
                "coverage": round(self.coverage(ep, d0, d1), 4),
                "loss": self.loss(ep, h0, h1 + cm.latency_bound_s),
                "max_delay_s": round(max(delays), 4) if delays else None,
                "ring_bound_bytes": self.ring_bound(ep, d0, d1),
                "ring_bytes": self.ring_bytes,
                "complete": self.last_host.get(ep, 0) >= h1 + cm.latency_bound_s,
            }
        # independent check: nothing that was on the air before the prompt (as early as the prompt could be) is in action
        early = [f for f in segs["action"]["frames"] if f["dev_us"] < now_dev + uu]
        return {"ok": True, "epoch": ep, "now_host": now_host, "now_dev": now_dev, "now_uncertainty_s": u,
                "clock": cm.summary(), "segments": segs, "pre_prompt_frames_in_action": len(early)}


def transcript_steps(timeline):
    """guided steps of a stored session: for each action prompt (an operator marker containing 'NOW:'), its host time,
    the step id, the action duration requested by the preceding Record request and the hold-up between instruction and
    prompt. Used to replay the original sessions through the new segmenter."""
    import json
    steps = []
    last_req = {}
    last_instr = None
    for m in timeline.marks:
        t = m["text"]
        g = re.match(r"operator: \[([^\]]+)\] (.*)$", t)
        if not g:
            continue
        sid, body = g.group(1), g.group(2)
        if body.startswith("request "):
            try:
                req = json.loads(body[len("request "):])
            except ValueError:
                continue
            last_req = req
            if req.get("segment") == "action":
                last_req = dict(req, _host=m["host_t"])
        elif body.startswith("NOW:"):
            steps.append({"step": sid, "now_host": m["host_t"], "action_s": float(last_req.get("seconds", 6)),
                          "ch": last_req.get("ch"), "record_host": last_req.get("_host"),
                          "instruction_host": last_instr})
        else:
            last_instr = m["host_t"]
    return steps
