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


@register
class SnifferWebCapture(Parser):
    """recordings saved by mpm-v2's browser sniffer page (raphaelcoeffic/mpmv2 tools/sniffer_web/index.html, GPL-3.0):
    "# fasst-capture <n>" header lines ("# key: value"), then per recording "@step <n> <title>", "@system <name>",
    "@note <text>", "@time <ISO>" and the bench's own lines. Raw captures after a sync ("@raw <us> <ch> <hex> ...")
    are air bits; "@rx <us> <ch> <hex> ..." are packets the bench decoded with a preset (payload level). Operator
    prompts ("@mark <ms> <text>"), surveys ("@rssi ..."), resets ("# mpm-v2 bench ready ...", "@restart ...") and the
    bench's answers are kept as annotations, never discarded. Bytes as in the file; nothing is inferred from the page's
    system names (they are the contributor's statement)."""
    name = "mpmv2-sniffer-web"
    REC = re.compile(r"@(raw|rx) (\d+) (\d+) ((?:%s)+)((?: \S+=\S+| \S+)*)\s*$" % HEXB)

    def sniff(self, text):
        return 0.99 if re.match(r"\A\ufeff?# fasst-capture \d+", text) else 0.0

    def parse(self, text):
        header, segs, recs, marks, notes, body = {}, [], [], [], [], {}
        counts = {"raw": 0, "rx": 0}
        mal = other = 0
        seg = -1
        cur = {}
        lines = text.splitlines()
        for ln, l in enumerate(lines, 1):
            st = l.strip()
            if ln == 1 and st.startswith("# fasst-capture"):
                header["format_version"] = st.split()[-1]
                continue
            if st.startswith("# ") and ":" in st and seg < 0:
                k, v = st[2:].split(":", 1)
                header[k.strip()] = v.strip()
                continue
            if st.startswith("@step "):
                p = st.split(" ", 2)
                cur = {"step": p[1] if len(p) > 1 else None, "title": p[2] if len(p) > 2 else ""}
                seg = len(segs)
                # "statements": what the page or the contributor wrote (step title, system name, note): annotations only.
                # "reported": settings the bench itself acknowledged (preset, channel, sync): the tool's settings
                segs.append({"seg": seg, "line": ln, "reported": {}, "statements": dict(cur)})
                continue
            if st.startswith(("@system ", "@note ", "@time ")) and seg >= 0:
                k, v = st[1:].split(" ", 1)
                segs[seg]["statements"][k] = v
                continue
            if seg >= 0 and st.startswith("@ok "):
                w = st[4:].split()
                if w and w[0] in ("preset", "ch", "phy") and len(w) > 1:
                    segs[seg]["reported"][w[0]] = " ".join(w[1:])
                elif w and w[0].startswith("sync="):
                    segs[seg]["reported"]["sync"] = " ".join(w)
            if st.startswith("@mark "):
                p = st.split(" ", 2)
                marks.append({"line": ln, "seg": seg, "ms": int(p[1]) if len(p) > 1 and p[1].isdigit() else None,
                              "text": (p[2] if len(p) > 2 else "")[:300], "kind": "operator prompt"})
                continue
            m = self.REC.match(st)
            if m:
                if seg < 0:
                    seg = 0
                    segs.append({"seg": 0, "line": ln, "reported": {}})
                kv = dict(x.split("=", 1) for x in m.group(5).split() if "=" in x)
                try:
                    lv = int(float(kv["rssi"])) if "rssi" in kv else None
                except ValueError:
                    lv = None
                counts[m.group(1)] += 1
                recs.append({"line": ln, "seg": seg, "ch": int(m.group(3)), "t_us": int(m.group(2)), "dt_us": None,
                             "data": m.group(4).lower(), "level_dbm": lv, "kind": m.group(1),
                             "crc": kv.get("crc")})
                continue
            if st.startswith(("@raw", "@rx ")):
                mal += 1
                continue
            if st.startswith(("@rssi", "@burst", "@ok", "@err", "@end", "@restart", "@serial", "@dropped", "@lock", "@period",
                              "@fasst", "@fh", "@map", "@part", "@gapch", "@check", "# mpm-v2 bench ready")):
                marks.append({"line": ln, "seg": seg, "kind": "check" if st.startswith("@check") else "bench line", "text": st[:2000]})
                continue
            if seg >= 0 and st and not st.startswith("@"):
                body.setdefault(seg, []).append((ln, l))      # device lines (XN297Dump through a MULTI module)
            other += 1
        # XN297Dump output recorded by the page's listen-only MULTI path: each step's device lines parsed as the dump
        # tool's own output (payload level), its address segments kept beside the step segments
        xn = 0
        for sg in sorted(body):
            items = body[sg]
            t = "\n".join(x[1] for x in items) + "\n"
            p = XN297EnhancedText() if XN297EnhancedText().sniff(t) else XN297DumpText() if XN297DumpText().sniff(t) >= 0.5 else None
            if not p:
                continue
            d = p.parse(t)
            base = len(segs)
            for g in d["segments"]:
                segs.append({"seg": base + g["seg"], "line": items[g["line"] - 1][0], "reported": g["reported"], "step_segment": sg})
            for r in d["records"]:
                r = dict(r, line=items[r["line"] - 1][0], seg=base + r["seg"], kind="xn297dump")
                recs.append(r)
                xn += 1
            mal += d["quality"].get("malformed", 0)
            other -= len(d["records"])
        if xn:
            counts["xn297dump"] = xn
            notes.append("%d packets printed by XN297Dump on a MULTI-Module (payload as the dump tool printed it)" % xn)
        # one evidence level per import: raw air bits when the file has raw captures; otherwise the bench's decoded
        # packets. The other kind is counted and kept in the original file, never mixed into the same analysis.
        level = "raw" if counts["raw"] else "payload"
        keep = "raw" if counts["raw"] else "rx"
        used = [r for r in recs if r["kind"] == keep or (keep == "rx" and r["kind"] == "xn297dump")]
        used.sort(key=lambda r: r["line"])
        if counts["raw"] and counts["rx"]:
            notes.append("%d decoded @rx packets are kept in the original file and not analysed with the %d raw captures"
                         % (counts["rx"], counts["raw"]))
        if any(m["text"].startswith(("@restart", "# mpm-v2 bench ready")) for m in marks if m["kind"] == "bench line"):
            notes.append("the bench restarted during the recording (watchdog): settings were re-applied by the page")
        return {"format": self.name, "level": level, "records": used, "segments": segs, "markers": marks, "channel_order": [],
                "source_header": header, "counts": dict(counts, malformed=mal, other=other),
                "quality": {"lines": len(lines), "record_lines": len(used) + mal, "parsed": len(used), "malformed": mal,
                            "other": other, "timing": "bench clock in microseconds (one device per recording)",
                            "level": "dBm where the bench reports it", "notes": notes or ([] if used else ["no packet or raw capture line"])},
                "possible": (["packet families by constant bytes", "byte roles", "channels", "intervals on the bench clock",
                              "frame check search over the captured bytes"] if used else []),
                "not_possible": (["bits before the sync word the bench was set to", "frames that did not match that sync"]
                                 if level == "raw" else ["sync, whitening and frame check discovery: the bench decoded these "
                                                         "packets with a preset, which is an assumption of the recording"])}


def detect(text):
    """-> (best parser or None, [(name, confidence)])"""
    sc = sorted(((p.sniff(text), p.name, p) for p in PARSERS), key=lambda x: -x[0])
    best = sc[0] if sc and sc[0][0] >= 0.5 else None
    return (best[2] if best else None), [(n, round(c, 2)) for c, n, _ in sc]
