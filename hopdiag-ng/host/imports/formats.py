"""Parsers for capture dumps, by content. A parser never fills in a value the file does not contain.

Plug-in interface: subclass Parser, set `name`, implement sniff(text) -> 0..1 and parse(text) -> dict, and call
register(). The normalised form is the same for every format:

  {"format": name, "level": "payload" | "raw",
   "records":  [{"line", "seg", "ch" | None, "t_us" | None, "dt_us" | None, "data": hex, "level_dbm" | None}],
   "segments": [{"seg", "line", "reported": {...}}]      settings the CAPTURE TOOL printed (measurement metadata)
   "markers":  [{"line", "text"}]                         free text and operator notes found in the file (untrusted)
   "quality":  {"lines", "record_lines", "parsed", "malformed", "other", "timing", "level", "notes": [...]},
   "possible": [...], "not_possible": [...]}              which analyses this file can and cannot support

level "payload": the tool already removed sync, scrambling and check (XN297Dump prints the payload of frames whose
check it accepted), so framing, whitening and check discovery are NOT possible from such a file.
level "raw": bytes as captured after a sync word (bench lines), with the instrument's clock and level."""
from __future__ import annotations

import re

PARSERS = []


def register(cls):
    PARSERS.append(cls())
    return cls


class Parser:
    name = "?"

    def sniff(self, text):
        return 0.0

    def parse(self, text):
        raise NotImplementedError


HEXB = r"(?:[0-9A-Fa-f]{2})"


@register
class XN297DumpText(Parser):
    """debug output of the MULTI-Module XN297Dump protocol (Multiprotocol/XN297Dump_nrf24l01.ino, pinned a4c78ca).
    'Time' is the timer difference to the previously received packet (source lines 489-494), not a time stamp."""
    name = "xn297dump-text"
    RX = re.compile(r"RX on channel:\s*(\d+),\s*Time:\s*(\d+)us\s*P:((?:\s+%s)+)\s*$" % HEXB)
    SEG = re.compile(r"XN297 dump, address length=(\d+), bitrate=(\S+)")
    DET = re.compile(r"(?:(250K|1M|2M)\s+)?C=(\d+)\s+S=([YN])\s+A=((?:\s*%s)+)\s+P\((\d+)\)=((?:\s*%s)+)" % (HEXB, HEXB))
    ORD = re.compile(r"^\s*(\d+):\s+(\d+)us\s*$")
    RATE = {"250K": 250_000, "1M": 1_000_000, "2M": 2_000_000}

    def sniff(self, text):
        n = len(re.findall(r"RX on channel:", text[:400_000]))
        k = len(re.findall(r"XN297 dump, address length=|Packet detected|C=\d+ S=[YN] A=", text[:400_000]))
        return 0.95 if n >= 3 else 0.7 if (n or k) else 0.0

    def parse(self, text):
        recs, segs, marks, order = [], [], [], []
        mal = other = 0
        seg = -1
        lines = text.splitlines()
        for ln, l in enumerate(lines, 1):
            s = l.strip()
            if not s:
                continue
            m = self.RX.search(s)
            if m:
                if seg < 0:
                    seg = 0
                    segs.append({"seg": 0, "line": ln, "reported": {}})
                recs.append({"line": ln, "seg": seg, "ch": int(m.group(1)), "t_us": None, "dt_us": int(m.group(2)),
                             "data": "".join(m.group(3).split()).lower(), "level_dbm": None})
                continue
            if "RX on channel" in s:
                mal += 1
                continue
            m = self.SEG.search(s)
            if m:
                seg = len(segs)
                segs.append({"seg": seg, "line": ln, "reported": {"address_bytes": int(m.group(1)), "bitrate": self.RATE.get(m.group(2), m.group(2))}})
                continue
            m = self.DET.search(s)
            if m:
                seg = len(segs)
                rep = {"channel": int(m.group(2)), "scrambled": m.group(3) == "Y", "address": "".join(m.group(4).split()).lower(),
                       "payload_bytes": int(m.group(5))}
                if m.group(1):
                    rep["bitrate"] = self.RATE[m.group(1)]
                segs.append({"seg": seg, "line": ln, "reported": rep})
                recs.append({"line": ln, "seg": seg, "ch": int(m.group(2)), "t_us": None, "dt_us": None,
                             "data": "".join(m.group(6).split()).lower(), "level_dbm": None})
                continue
            m = self.ORD.match(l)
            if m:
                order.append({"line": ln, "ch": int(m.group(1)), "offset_us": int(m.group(2))})
                continue
            other += 1
            if not s.startswith(("Trying RF channel", "Multiprotocol version", "Module Flash", "EEPROM", "Protocol selection")) and len(marks) < 200:
                marks.append({"line": ln, "text": s[:200]})
        q = {"lines": len(lines), "record_lines": len(recs) + mal, "parsed": len(recs), "malformed": mal, "other": other,
             "timing": "interval to the previously received packet, as printed by the dump tool (no absolute time)",
             "level": "absent", "notes": []}
        if order:
            q["notes"].append("the tool's own channel-order table is present (%d rows)" % len(order))
        if not recs:
            q["notes"].append("no packet line in this file")
        return {"format": self.name, "level": "payload", "records": recs, "segments": segs, "markers": marks, "channel_order": order,
                "quality": q,
                "possible": (["packet families by length and constant bytes", "byte roles (constant, counter-like, variable)", "channels and channel order as visited by the tool",
                              "intervals between received packets", "checks computed over the payload bytes"] if recs else []),
                "not_possible": ["sync word, scrambling and frame check discovery: the tool removed them before printing",
                                 "FEC and hardware reception validation", "signal level", "frames the tool rejected (failed check) are not in the file",
                                 "absolute timing and true hop order when the tool was scanning channels"]}


@register
class XN297EnhancedText(Parser):
    """Enhanced scanner output; CRC-failure events contain no payload bytes."""
    name = "xn297dump-enhanced-text"
    RX = re.compile(r"^RX:\s*(\d+)us\s+C=(\d+)\s+(.*)$")
    PKT = re.compile(r"^(?:Enhanced pid=(\d+)\s+)?S=([YN])\s+A=\s*((?:%s\s*)+)P\((\d+)\)=\s*((?:%s\s*)*)$" % (HEXB, HEXB))

    def sniff(self, text):
        return 0.98 if re.search(r"(?m)^RX:\s*\d+us C=\d+ Enhanced pid=", text[:400_000]) else 0.0

    def parse(self, text):
        records, segments, rejected, markers = [], [], [], []
        malformed = other = 0
        previous_channel = None
        for line, raw in enumerate(text.splitlines(), 1):
            match = self.RX.fullmatch(raw.strip())
            if not match:
                previous_channel = None
                continue
            printed, channel, body = int(match[1]), int(match[2]), match[3]
            if body == "Bad CRC":
                rejected.append({"line": line, "ch": channel, "printed_us": printed})
                previous_channel = None
                continue
            packet = self.PKT.fullmatch(body)
            if not packet or len(packet[5].split()) != int(packet[4]):
                malformed += 1
                previous_channel = None
                continue
            address = "".join(packet[3].split()).lower()
            reported = {"address": address, "scrambled": packet[2] == "Y"}
            continuous = previous_channel == channel and segments and segments[-1]["reported"] == reported
            if not continuous:
                segments.append({"seg": len(segments), "line": line, "reported": reported})
            records.append({"line": line, "seg": len(segments) - 1, "ch": channel,
                            "t_us": None, "dt_us": printed if continuous else None,
                            "printed_us": printed, "pid": int(packet[1]) if packet[1] is not None else None,
                            "data": "".join(packet[5].split()).lower(), "level_dbm": None})
            previous_channel = channel
        # Mixed AUTO/scanner logs can also contain the older packet format.
        # Mask scanner lines instead of shifting their original line numbers.
        legacy = XN297DumpText().parse("\n".join("" if self.RX.fullmatch(l.strip()) else l for l in text.splitlines()))
        offset = len(segments)
        for segment in legacy["segments"]:
            segment["seg"] += offset
        for record in legacy["records"]:
            record["seg"] += offset
        records.extend(legacy["records"])
        records.sort(key=lambda r: r["line"])
        segments.extend(legacy["segments"])
        segments.sort(key=lambda r: r["line"])
        malformed += legacy["quality"]["malformed"]
        other += legacy["quality"]["other"]
        return {"format": self.name, "level": "payload", "records": records, "segments": segments,
                "markers": legacy["markers"], "channel_order": legacy["channel_order"], "rejected": rejected,
                "quality": {"lines": len(text.splitlines()), "record_lines": len(records) + malformed,
                            "parsed": len(records), "malformed": malformed, "rejected": len(rejected), "other": other,
                            "timing": "printed intervals only between consecutive accepted records on the same channel; gaps after CRC failures are unknown",
                            "level": "absent", "notes": ["first arrival and arrivals after Bad CRC have no trustworthy interval"]},
                "possible": ["decoded payload sequences", "tool-reported CRC failure count", "within-segment arrival intervals"],
                "not_possible": ["RF sync, whitening, FEC, frame check or hardware reception validation",
                                 "rejected frame bytes", "timing across CRC failures or channel changes"]}


@register
class BenchLines(Parser):
    """event lines of the capture instruments used in this project (@raw <t_us> <ch> <hex> rssi=<dBm>), bare or inside a
    transcript (<utc> <clock> <dir> <text>)"""
    name = "bench-lines"
    RAW = re.compile(r"@raw (\d+) (\d+) ((?:%s)+)((?: \S+=\S+)*)\s*$" % HEXB)

    def sniff(self, text):
        n = len(re.findall(r"@raw \d+ \d+ [0-9a-f]{4,}", text[:400_000]))
        return 0.95 if n >= 3 else 0.0

    def parse(self, text):
        recs, segs, marks = [], [], []
        mal = other = 0
        seg, cur = -1, {}
        lines = text.splitlines()
        for ln, l in enumerate(lines, 1):
            p = l.split(" ", 3)
            body, d = (p[3], p[2]) if len(p) == 4 and p[2] in "<>M" and p[0][:2] == "20" else (l, "<")
            if d == "M":
                marks.append({"line": ln, "text": body[:200]})
                continue
            if d == ">":
                w = body.split()
                if w and w[0] in ("preset", "phy", "ch", "sync", "chip"):
                    cur = dict(cur, **{w[0]: " ".join(w[1:])})
                if w and w[0] == "rxraw":
                    seg = len(segs)
                    segs.append({"seg": seg, "line": ln, "reported": dict(cur, rxraw=" ".join(w[1:]))})
                continue
            m = self.RAW.match(body.strip())
            if m:
                if seg < 0:
                    seg = 0
                    segs.append({"seg": 0, "line": ln, "reported": {}})
                kv = dict(x.split("=", 1) for x in m.group(4).split())
                try:
                    lv = int(kv["rssi"]) if "rssi" in kv else None
                except ValueError:
                    lv = None
                recs.append({"line": ln, "seg": seg, "ch": int(m.group(2)), "t_us": int(m.group(1)), "dt_us": None, "data": m.group(3).lower(), "level_dbm": lv})
            elif body.startswith("@raw"):
                mal += 1
            else:
                other += 1
        return {"format": self.name, "level": "raw", "records": recs, "segments": segs, "markers": marks, "channel_order": [],
                "quality": {"lines": len(lines), "record_lines": len(recs) + mal, "parsed": len(recs), "malformed": mal, "other": other,
                            "timing": "instrument clock in microseconds (32-bit, one instrument)", "level": "dBm where the instrument reports it",
                            "notes": [] if recs else ["no @raw line in this file"]},
                "possible": ["packet families by constant bytes", "byte roles", "channels", "intervals on the instrument clock", "frame check search over the captured bytes"] if recs else [],
                "not_possible": ["bits before the sync word the instrument was set to", "frames that did not match that sync"]}


def detect(text):
    """-> (best parser or None, [(name, confidence)])"""
    sc = sorted(((p.sniff(text), p.name, p) for p in PARSERS), key=lambda x: -x[0])
    best = sc[0] if sc and sc[0][0] >= 0.5 else None
    return (best[2] if best else None), [(n, round(c, 2)) for c, n, _ in sc]
