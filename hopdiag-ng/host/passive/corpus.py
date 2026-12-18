"""Acceptance corpus: verbatim mpm_bench_capture logs cut into ACQUISITION SEGMENTS (one capture command each), with
the operator's state annotations kept SEPARATE from the data.

A segment is everything the instrument reported between one capture command (rxraw / rx / rssiscan / rssitrace) and
the next stop or capture command, together with the configuration in force (preset, phy, channel, sync) as the log's
own commands set it. Nothing is inferred about the transmitter here.

The state annotation (corpus/<name>/states.json) is what the OPERATOR did (transmitter on/off, receiver on/off,
which controls were moved), taken from the log's own `M` markers and the operator's statements. In a live run the
discovery engine asks the operator for these actions; in replay the annotation plays the operator's part. It never
carries protocol knowledge."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
from dataclasses import dataclass, field

CAPTURE_CMDS = ("rxraw", "rx", "rssiscan", "rssitrace")
PRESET_RATE = {"nrf250k": 250_000, "nrf1m": 1_000_000, "nrf2m": 2_000_000, "nrf2mble": 2_000_000,
               "gfsk1m": 1_000_000, "flysky": 500_000}


@dataclass
class Segment:
    source: str
    index: int
    line_from: int
    line_to: int
    utc_from: str
    utc_to: str
    config: dict
    marker: str
    command: str
    events: list = field(default_factory=list)       # verbatim instrument lines ('@raw ...', '@rssi ...', ...)
    continued: bool = False                           # same capture command, after an operator marker

    @property
    def kind(self):
        return self.command.split()[0]

    def summary(self):
        return {"source": self.source, "index": self.index, "lines": [self.line_from, self.line_to],
                "utc": [self.utc_from, self.utc_to], "config": self.config, "marker": self.marker,
                "command": self.command, "events": len(self.events),
                "continued": self.continued}


def _open(path, mode="rb"):
    kw = {"encoding": "utf-8", "errors": "replace"} if "t" in mode else {}
    return gzip.open(path, mode, **kw) if path.endswith(".gz") else open(path, mode, **kw)


def sha256(path):
    """hash of the CONTENT (a .gz source is hashed after decompression, so it matches the sealed original)"""
    h = hashlib.sha256()
    with _open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def parse_log(path, name=None):
    """-> list[Segment]. Configuration is tracked from the commands; a refused command (@err) does not change it."""
    name = name or os.path.basename(path)
    cfg = {"preset": None, "rate": None, "phy": None, "ch": None, "sync": None}
    marker, segs, cur, pending = "", [], None, None
    with _open(path, "rt") as f:
        for n, line in enumerate(f, 1):
            p = line.rstrip("\n").split(" ", 3)
            if len(p) < 4:
                continue
            utc, _, d, text = p
            if d == "M":
                marker = text.strip()
                if cur:                       # an operator action during a capture: split the segment there
                    cur.line_to, cur.utc_to = n - 1, utc
                    segs.append(cur)
                    cur = Segment(name, len(segs), n, n, utc, utc, dict(cur.config), marker, cur.command,
                                  continued=True)
                continue
            if d == ">":
                w = text.split()
                if not w:
                    continue
                pending = w
                if w[0] == "stop" or w[0] in CAPTURE_CMDS:
                    if cur:
                        cur.line_to, cur.utc_to = n - 1, utc
                        segs.append(cur)
                        cur = None
                if w[0] in CAPTURE_CMDS:
                    cur = Segment(name, len(segs), n, n, utc, utc, dict(cfg), marker, text.strip())
                continue
            if d == "<":
                t = text.strip()
                if t.startswith("@err") and pending:
                    pending = None
                    if cur and cur.line_from >= n - 1:
                        cur.config["refused"] = True
                    continue
                if t.startswith("@ok") and pending:
                    w = pending
                    kv = dict(x.split("=", 1) for x in t.split()[1:] if "=" in x)
                    if w[0] == "preset" and len(w) > 1:
                        cfg.update(preset=w[1], rate=PRESET_RATE.get(w[1]), phy=None)
                        if "rate" in kv:
                            cfg["rate"] = int(kv["rate"])
                    elif w[0] == "phy" and len(w) > 1:
                        cfg.update(phy=" ".join(w[1:]), rate=int(w[1]))
                    elif w[0] == "ch" and len(w) > 1:
                        cfg["ch"] = int(w[1])
                    elif w[0] == "sync":
                        # the device's own readback: sync=<32-bit hex> bits=<n> [alt=<hex>]
                        nb = int(kv.get("bits", 4 * len(w[1]) if len(w) > 1 else 0))
                        sv = kv.get("sync", w[1] if len(w) > 1 else "")
                        cfg["sync"] = sv[-nb // 4:].lower() if nb else None
                        cfg["sync_bits"] = nb
                        cfg["sync_alt"] = kv["alt"][-nb // 4:].lower() if "alt" in kv and nb else None
                    elif w[0] == "info" and "rate" in kv:
                        cfg["rate"] = int(kv["rate"])
                        if "ch" in kv:
                            cfg["ch"] = int(kv["ch"])
                    if cur and w[0] in CAPTURE_CMDS:
                        cur.config = dict(cfg)
                    pending = None
                    continue
                if cur and t.startswith("@") and not t.startswith("@ok"):
                    cur.events.append(t)
                    cur.line_to, cur.utc_to = n, utc
    if cur:
        segs.append(cur)
    for i, s in enumerate(segs):
        s.index = i
    return segs


def load_corpus(root):
    """root/manifest.json lists sources (path relative to root, sha256, provenance) and the states file"""
    man = json.load(open(os.path.join(root, "manifest.json"), encoding="utf-8"))
    bad = []
    segs = []
    for src in man["sources"]:
        p = os.path.join(root, src["path"])
        if sha256(p) != src["sha256"]:
            bad.append(src["path"])
            continue
        segs += parse_log(p, src["id"])
    if bad:
        raise SystemExit("corpus files altered: %s" % bad)
    states = json.load(open(os.path.join(root, man["states"]), encoding="utf-8"))
    for s in segs:
        s.config["state"] = state_of(states, s)
    return man, segs


def state_of(states, seg):
    """first rule whose source matches and whose marker regex / line range contains the segment"""
    for r in states["rules"]:
        if r["source"] != seg.source:
            continue
        if r.get("marker_phase"):
            # a run of this engine: its own operator markers carry the phase it requested ("operator: [phase] ...")
            m = re.search(r"operator: \[([A-Za-z0-9_]+)\]", seg.marker or "")
            if m:
                return m.group(1)
            continue
        if "marker" in r and not re.search(r["marker"], seg.marker or "", re.I):
            continue
        if "lines" in r and not (r["lines"][0] <= seg.line_from <= r["lines"][1]):
            continue
        return r["state"]
    return states.get("default", "unannotated")
