#!/usr/bin/env python3
"""Reference oracle for SHARED_VALIDATOR_BEHAVIORAL_SPEC.md (behaviour "hdng-capture-canon/1").

Stdlib only. This is test reference code for the behavioural specification, not a production validator: it exists so
that the expected outcome of every public equivalence vector is computed by an executable reading of the spec rather
than written by hand, and so that a JavaScript port can be compared with it field by field. Section numbers (S2..S12)
refer to the specification.

All arithmetic is integer arithmetic so that Python and JavaScript give identical results (no float medians, no
float shares: a share test "a/b > p/q" is evaluated as a*q > p*b).
Status of everything produced with it: emulator/simulated. No hardware validation is claimed."""
from __future__ import annotations

import hashlib
import re

SPEC = "hdng-capture-canon/1"
T = {
    "min_packets": 30, "max_malformed": (5, 100), "max_loss": (5, 100), "max_discontinuity": (5, 100),
    "min_channels_hop": 3, "min_frames_per_channel": 3, "min_intervals": 10, "near_median": (1, 20),
    "regular_share": (3, 10), "sustain": 5, "counter_change": (1, 2), "min_regime_frames": 5, "repeat_share": (9, 10),
    "dedup_window": 8, "max_interval_us": 60_000_000, "partition_purity": (9, 10), "cycle_min_traversals": 2,
}
XN297DUMP_PROTOCOL = 63
_HH = r"[0-9A-Fa-f]{2}"
_W = r"[ \t]"
RE_AUTO = re.compile(r"RX on channel:%s*(\d+),%s*Time:%s*(\d+)us%s*P:((?:%s+%s)+)" % (_W, _W, _W, _W, _W, _HH))
RE_DET = re.compile(r"(?:(250K|1M|2M)%s+)?C=(\d+)%s+(?:Enhanced pid=(\d+)%s+)?S=([YN])%s+A=((?:%s*%s)+)%s+P\((\d+)\)=((?:%s*%s)+)"
                    % (_W, _W, _W, _W, _W, _HH, _W, _W, _HH))
RE_ENH = re.compile(r"RX:%s*(\d+)us%s+C=(\d+)%s+(?:Enhanced pid=(\d+)%s+)?S=([YN])%s+A=%s*((?:%s%s*)+)P\((\d+)\)=%s*((?:%s%s*)*)"
                    % (_W, _W, _W, _W, _W, _W, _HH, _W, _W, _HH, _W))
RE_ENH_BAD = re.compile(r"RX:%s*(\d+)us%s+C=(\d+)%s+Bad CRC" % (_W, _W, _W))
RE_ABS = re.compile(r"@(raw|rx) (\d+) (\d+) ((?:%s)+)((?: [^ \t]+)*)" % _HH)
RE_KEYWORD = re.compile(r"RX on channel|^RX:|^@raw|^@rx |C=\d+%s+(?:Enhanced pid=\d+%s+)?S=[YN]" % (_W, _W))
RE_PROTO = re.compile(r"^Protocol selected:%s*(\d+)" % _W)
RE_USBDROP = re.compile(r"(?:^|[ \t])usbdrop=(\d+)(?:[ \t]|$)")
STATUS_PREFIXES = ("XN297 dump, address length=", "Detecting XN297", "Trying RF channel", "Protocol selected:", "Proto=",
                   "Multiprotocol version", "Module Flash", "EEPROM", "Channel=", "Packet detected", "Bad frame",
                   "No input signal", "TEL_BUF_FULL", "#", "@", "-----")
EPOCH_BREAKS = ("# mpm-v2 bench ready", "# hdng-rx ready", "@restart")
FORBIDDEN = set(chr(c) for c in range(0, 32) if c != 9) | {"\x7f", "\ufffd", "\x85", "\u2028", "\u2029"}
STEPS = ("tx_alone", "bind", "link_rest", "control", "switches", "rx_alone")

REASON_VERDICT = {
    "VALID": "valid",
    "INS_NOT_A_CAPTURE": "insufficient", "CON_WRONG_DEVICE_MODE": "contradictory", "INS_GARBLED": "insufficient",
    "INS_TRANSPORT_LOSS": "insufficient", "INS_TOO_FEW_PACKETS": "insufficient", "CON_REPEATED_RECORDING": "contradictory",
    "CON_FOREIGN_EMITTER": "contradictory", "CON_TX_ALONE_LINK_PRESENT": "contradictory",
    "INS_BIND_STARTED_LATE": "insufficient", "INS_BIND_NEVER_BOUND": "insufficient", "CON_REST_MOVEMENT": "contradictory",
    "LIM_FIXED_CHANNEL": "instrument-limited", "INS_CHANNELS_FROM_OTHER_EMITTER": "insufficient",
    "INS_TOO_FEW_CHANNELS": "insufficient", "LIM_TIMING_NOT_PROVIDED": "instrument-limited",
    "INS_TOO_FEW_INTERVALS": "insufficient", "LIM_IRREGULAR_SCAN_TIMING": "instrument-limited",
    "INS_NO_MOVEMENT": "insufficient", "INS_NO_SWITCH_CHANGE": "insufficient",
    "CON_SAME_BYTES_AS_OTHER_CONTROL": "contradictory", "CON_RX_ALONE_TX_ON": "contradictory",
}
REASON_INSTRUCTION = {
    "VALID": None, "INS_NOT_A_CAPTURE": "I_RECORD_WITH_TOOL_RUNNING", "CON_WRONG_DEVICE_MODE": "I_SELECT_XN297DUMP_AUTO",
    "INS_GARBLED": "I_CLOSE_OTHER_PROGRAMS", "INS_TRANSPORT_LOSS": "I_KEEP_PAGE_IN_FRONT",
    "INS_TOO_FEW_PACKETS": "I_CLOSER_FULL_TIME", "CON_REPEATED_RECORDING": "I_MAKE_NEW_RECORDING",
    "CON_FOREIGN_EMITTER": "I_REMOVE_OTHER_DEVICES", "CON_TX_ALONE_LINK_PRESENT": "I_AIRCRAFT_OFF",
    "INS_BIND_STARTED_LATE": "I_START_RECORDING_THEN_POWER", "INS_BIND_NEVER_BOUND": "I_KEEP_RECORDING_UNTIL_BOUND",
    "CON_REST_MOVEMENT": "I_HANDS_OFF_THROTTLE_LOW", "LIM_FIXED_CHANNEL": "I_OPTIONAL_XN297DUMP_AUTO",
    "INS_CHANNELS_FROM_OTHER_EMITTER": "I_REMOVE_OTHER_DEVICES", "INS_TOO_FEW_CHANNELS": "I_FULL_TIME_HANDS_OFF",
    "LIM_TIMING_NOT_PROVIDED": None, "INS_TOO_FEW_INTERVALS": "I_FULL_TIME", "LIM_IRREGULAR_SCAN_TIMING": None,
    "INS_NO_MOVEMENT": "I_MOVE_CONTROL_END_TO_END", "INS_NO_SWITCH_CHANGE": "I_FLIP_EACH_SWITCH",
    "CON_SAME_BYTES_AS_OTHER_CONTROL": "I_MOVE_ONLY_THIS_CONTROL", "CON_RX_ALONE_TX_ON": "I_TX_OFF_AIRCRAFT_ON",
}


def gt(a, b, frac):
    """a/b > p/q without floats (b > 0)"""
    p, q = frac
    return a * q > p * b


def ge(a, b, frac):
    p, q = frac
    return a * q >= p * b


# ------------------------------------------------------------------ S2-S4: bytes -> canonical lines -> records
def canonical_text(data: bytes):
    """S2/S3: strip one leading UTF-8 BOM, decode UTF-8 with U+FFFD replacement, normalise CRLF and lone CR to LF.
    Returns (complete_lines, partial_tail or None)."""
    if data[:3] == b"\xef\xbb\xbf":
        data = data[3:]
    text = data.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
    parts = text.split("\n")
    tail = parts.pop()
    return parts, (tail if tail != "" else None)


def reassemble(chunks):
    """S3.1: what a streaming reader must produce from arbitrarily split chunks: identical to canonical_text(join)."""
    return canonical_text(b"".join(chunks))


def parse(data: bytes, head_boundary="unknown"):
    lines, tail = canonical_text(data)
    recs, rejected, other, malformed, status = [], 0, 0, 0, []
    partial_head = None
    max_rec_bytes = 0
    epoch, prev_enh, usbdrop, serial_errors, has_header = 0, None, [], 0, False
    for ln, raw in enumerate(lines, 1):
        s = raw.strip(" \t")
        if not s:
            prev_enh = None
            continue
        if any(c in FORBIDDEN for c in s):
            if RE_KEYWORD.search(s):
                malformed += 1
            else:
                other += 1
            prev_enh = None
            continue
        m = RE_AUTO.fullmatch(s)
        if m:
            recs.append({"line": ln, "kind": "auto", "ch": int(m[1]), "dt": int(m[2]), "t": None, "addr": None,
                         "data": "".join(m[3].split()).lower(), "epoch": epoch})
            prev_enh = None
            continue
        m = RE_ENH.fullmatch(s)
        if m:
            data_hex = "".join(m[7].split()).lower()
            if len(data_hex) // 2 != int(m[6]):
                malformed += 1
                prev_enh = None
                continue
            addr = "".join(m[5].split()).lower()
            ch = int(m[2])
            cont = prev_enh == (ch, addr)
            recs.append({"line": ln, "kind": "enh", "ch": ch, "dt": int(m[1]) if cont else None, "t": None,
                         "addr": addr, "data": data_hex, "epoch": epoch})
            prev_enh = (ch, addr)
            continue
        prev_enh = None
        if RE_ENH_BAD.fullmatch(s):
            rejected += 1
            continue
        m = RE_DET.fullmatch(s)
        if m:
            data_hex = "".join(m[7].split()).lower()
            if len(data_hex) // 2 != int(m[6]):
                malformed += 1
                continue
            recs.append({"line": ln, "kind": "det", "ch": int(m[2]), "dt": None, "t": None,
                         "addr": "".join(m[5].split()).lower(), "data": data_hex, "epoch": epoch})
            continue
        m = RE_ABS.fullmatch(s)
        if m:
            max_rec_bytes = max(max_rec_bytes, len(s.encode("utf-8")) + 1)
            recs.append({"line": ln, "kind": "abs_" + m[1], "ch": int(m[3]), "dt": None, "t": int(m[2]), "addr": None,
                         "data": m[4].lower(), "epoch": epoch})
            continue
        if s.startswith(EPOCH_BREAKS):
            epoch += 1
        u = RE_USBDROP.search(s)
        if u and s.startswith("@ok"):
            usbdrop.append(int(u[1]))
        if s.startswith("@serial "):
            serial_errors += 1
        if s.startswith(("XN297 dump, address length=", "# fasst-capture", "# hdng-capture")):
            has_header = True
        if RE_KEYWORD.search(s):
            if ln == 1 and head_boundary == "unknown" and not s.startswith(("RX", "@")):
                partial_head = s           # S3.3: a merged or cut first line is the recording boundary, not damage
            else:
                malformed += 1
            continue
        if ln == 1 and head_boundary == "unknown" and not s.startswith(STATUS_PREFIXES):
            partial_head = s
            continue
        p = RE_PROTO.match(s)
        if p:
            status.append(("proto", int(p[1])))
        elif s.startswith("XN297 dump, address length="):
            status.append(("dump", XN297DUMP_PROTOCOL))
        other += 1
    # S4.2: one evidence level per recording: raw captures win over decoded @rx lines (as the importer)
    kinds = {r["kind"] for r in recs}
    if "abs_raw" in kinds and "abs_rx" in kinds:
        recs = [r for r in recs if r["kind"] != "abs_rx"]
    raw_count = len(recs)
    # S6: de-duplication of re-delivered lines (absolute clock only)
    kept, dups = [], 0
    for r in recs:
        if r["t"] is not None:
            key = (r["epoch"], r["t"], r["ch"], r["data"])
            if any((k["epoch"], k["t"], k["ch"], k["data"]) == key for k in kept[-T["dedup_window"]:] if k["t"] is not None):
                dups += 1
                continue
        kept.append(r)
    if "enh" in kinds:
        fmt = "xn297dump-enhanced-text"
    elif kinds & {"auto", "det"}:
        fmt = "xn297dump-text"
    elif kinds:
        fmt = "absolute-clock-lines"
    elif has_header or any(k == "dump" for k, _ in status):
        fmt = "xn297dump-text"
    else:
        fmt = None
    return {"records": kept, "raw_records": raw_count, "duplicates_removed": dups, "malformed": malformed,
            "other": other, "rejected_bad_crc": rejected, "partial_head": partial_head, "partial_tail": tail,
            "usbdrop": usbdrop, "serial_errors": serial_errors, "max_record_bytes": max_rec_bytes, "status": status, "format": fmt,
            "canonical_sha256": hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest(), "lines": len(lines)}


# ------------------------------------------------------------------ S7: identities and the main emitter
def identity(r):
    return ("addr", r["addr"]) if r["addr"] else ("len", len(r["data"]) // 2)


def count_ids(recs):
    order, n = [], {}
    for r in recs:
        i = identity(r)
        if i not in n:
            n[i] = 0
            order.append(i)
        n[i] += 1
    return order, n


def pick_main(recs, link_ids):
    order, n = count_ids(recs)
    pool = [i for i in order if i in link_ids] or order
    best = None
    for i in pool:                       # highest count; ties: earliest first occurrence (order is first-seen)
        if best is None or n[i] > n[best]:
            best = i
    return best


def _modal(values):
    c = {}
    for v in values:
        c[v] = c.get(v, 0) + 1
    top = max(c.values())
    return min(v for v, k in c.items() if k == top), top


def channel_attribution(own, kind, apply_partition):
    """S7.3: channels counted for coverage. Returns (own_channels, secondary_channels, partition_positions)."""
    per = {}
    for r in own:
        per.setdefault(r["ch"], []).append(r)
    cand = sorted(c for c, rs in per.items() if len(rs) >= T["min_frames_per_channel"])
    if kind != "len" or not apply_partition or len(cand) < 3:
        return cand, [], []
    n = min(len(r["data"]) for c in cand for r in per[c]) // 2
    modal = {}
    pure_pos = []
    for i in range(n):
        vals, ok = {}, True
        for c in cand:
            v, k = _modal([r["data"][2 * i:2 * i + 2] for r in per[c]])
            if not ge(k, len(per[c]), T["partition_purity"]):
                ok = False
                break
            vals[c] = v
        if ok and 2 <= len(set(vals.values())) < len(cand):
            pure_pos.append(i)
            for c in cand:
                modal.setdefault(c, []).append(vals[c])
    if not pure_pos:
        return cand, [], []
    anchor = min(cand, key=lambda c: (-len(per[c]), c))
    sig = modal[anchor]
    mine = [c for c in cand if modal[c] == sig]
    return mine, [c for c in cand if c not in mine], pure_pos


# ------------------------------------------------------------------ S8: byte roles
def modal_frames(recs):
    if not recs:
        return []
    order, n = [], {}
    for r in recs:
        L = len(r["data"])
        if L not in n:
            n[L] = 0
            order.append(L)
        n[L] += 1
    best = None
    for L in order:
        if best is None or n[L] > n[best]:
            best = L
    return [r for r in recs if len(r["data"]) == best and best]


def deterministic_cycle(runs, n_frames):
    """S8.2 rule 4: the run sequence follows a fixed successor function forming one cycle over all its values,
    traversed at least twice (a counter, phase or sequence field), whatever its step size, AND it changes faster than
    an operator holds a position (mean run length < sustain): a switch flipped back and forth with holds is a 2-cycle
    too, but its runs last hundreds of frames"""
    if len(runs) < 8 or n_frames >= T["sustain"] * len(runs):
        return False
    succ = {}
    for a, b in zip(runs, runs[1:]):
        if succ.setdefault(a, b) != b:
            return False
    vals = set(runs)
    if len(vals) < 2 or set(succ) != vals:
        return False
    start, seen, x = runs[0], [], runs[0]
    while x not in seen:
        seen.append(x)
        x = succ[x]
    return x == start and len(seen) == len(vals) and len(runs) - 1 >= T["cycle_min_traversals"] * len(vals)


def excluded_bytes(recs):
    fr = modal_frames(recs)
    if len(fr) < 3:
        return set()
    n = len(fr[0]["data"]) // 2
    out = set()
    for i in range(n):
        v = [int(r["data"][2 * i:2 * i + 2], 16) for r in fr]
        changes = sum(1 for a, b in zip(v, v[1:]) if a != b)
        if gt(changes, len(fr) - 1, T["counter_change"]):
            out.add(i)
            continue
        runs = [x for k, x in enumerate(v) if k == 0 or x != v[k - 1]]
        steps = {}
        for a, b in zip(runs, runs[1:]):
            d = (b - a) % 256
            steps[d] = steps.get(d, 0) + 1
        if len(runs) >= 8 and len(set(runs)) >= 6 and steps and max(steps.values()) * 10 >= 6 * (len(runs) - 1):
            out.add(i)
            continue
        by_ch = {}
        for r, x in zip(fr, v):
            by_ch.setdefault(r["ch"], []).append(x)
        if len(by_ch) >= 3:
            mv = [_modal(xs) for xs in by_ch.values()]
            if len({m for m, _ in mv}) == len(by_ch) and all(k * 10 >= 9 * len(xs) for (m, k), xs in zip(mv, by_ch.values())):
                out.add(i)
                continue
        if deterministic_cycle(runs, len(v)):
            out.add(i)
    return out


def moved_bytes(recs):
    fr = modal_frames(recs)
    if not fr:
        return []
    skip = excluded_bytes(recs)
    n = len(fr[0]["data"]) // 2
    out = []
    for i in range(n):
        if i in skip:
            continue
        c = {}
        for r in fr:
            b = r["data"][2 * i:2 * i + 2]
            c[b] = c.get(b, 0) + 1
        if sum(1 for k in c.values() if k >= T["sustain"]) >= 2:
            out.append(i)
    return out


# ------------------------------------------------------------------ S5: timing of the main emitter
def intervals(recs, main):
    basis = "none"
    dts, disc = [], 0
    prev = None
    for r in recs:
        mine = identity(r) == main
        if r["kind"] == "auto":
            basis = "printed-interval"
            if mine and prev is not None and identity(prev) == main and r["dt"] > 0:
                dts.append(r["dt"])
        elif r["kind"] == "enh":
            basis = "printed-interval"
            if mine and r["dt"] is not None and r["dt"] > 0:
                dts.append(r["dt"])
        elif r["t"] is not None:
            basis = "device-clock"
        prev = r
    if basis == "device-clock":
        own = [r for r in recs if identity(r) == main and r["t"] is not None]
        for a, b in zip(own, own[1:]):
            if a["epoch"] != b["epoch"]:
                continue
            d = (b["t"] - a["t"]) % (1 << 32)
            if 0 < d <= T["max_interval_us"]:
                dts.append(d)
            else:
                disc += 1
    return basis, dts, disc


def regular(dts):
    s = sorted(dts)
    m = s[(len(s) - 1) // 2]
    near = sum(1 for x in s if abs(x - m) * T["near_median"][1] <= m * T["near_median"][0])
    return ge(near, len(s), T["regular_share"]), m, near


# ------------------------------------------------------------------ S9-S11: the verdict
def _key(r):
    return (r["ch"], r["data"], r["dt"], r["t"])


def is_repeat(new, old):
    """S9.1: >= 90 % of the new records equal the accepted recording's at one alignment offset"""
    N, A = [_key(r) for r in new], [_key(r) for r in old]
    if len(N) < T["min_packets"]:
        return False
    need = T["repeat_share"]
    for k in range(-(len(N) - 1), len(A)):
        lo, hi = max(0, -k), min(len(N), len(A) - k)
        if hi - lo <= 0 or not ge(hi - lo, len(N), need):
            continue
        m = sum(1 for i in range(lo, hi) if N[i] == A[i + k])
        if ge(m, len(N), need):
            return True
    return False


def check(data: bytes, step, control=None, context=None, caps=None, head_boundary="unknown"):
    """-> {"spec", "verdict", "reason", "instruction", "repeat", "facts"}; context = earlier results of this function
    for the same session, in order (only accepted ones are used)."""
    if step not in STEPS:
        raise ValueError(step)
    caps = caps or {}
    p = parse(data, head_boundary)
    ctx = [c for c in (context or []) if c["verdict"] in ("valid", "instrument-limited")]
    recs = p["records"]
    facts = {"format": p["format"], "packets": len(recs), "raw_records": p["raw_records"], "malformed": p["malformed"],
             "duplicates_removed": p["duplicates_removed"], "partial_head": p["partial_head"] is not None,
             "partial_tail": p["partial_tail"] is not None, "canonical_sha256": p["canonical_sha256"], "flags": []}

    def out(reason, **extra):
        facts.update(extra)
        v = REASON_VERDICT[reason]
        return {"spec": SPEC, "verdict": v, "reason": reason, "instruction": REASON_INSTRUCTION[reason],
                "repeat": v in ("insufficient", "contradictory"), "facts": facts, "_recs": recs,
                "step": step, "control": control}

    # S10.1 integrity, in this order
    if not recs:
        last = next((v for k, v in reversed(p["status"])), None)
        if last is not None and last != XN297DUMP_PROTOCOL:
            return out("CON_WRONG_DEVICE_MODE")
        if p["format"] is None:
            return out("INS_NOT_A_CAPTURE")
    if p["malformed"] and gt(p["malformed"], p["raw_records"] + p["malformed"], T["max_malformed"]):
        return out("INS_GARBLED")
    # S5.4: usbdrop= is a BYTE counter (irx4_rx hal_write); lines lost >= ceil(bytes / longest record line)
    ud = p["usbdrop"]
    dropped_bytes = ud[-1] - ud[0] if len(ud) >= 2 and ud[-1] >= ud[0] else 0
    L = max(1, p["max_record_bytes"])
    loss = (dropped_bytes + L - 1) // L + p["serial_errors"]
    facts["lines_lost"] = loss
    if loss and gt(loss, p["raw_records"] + loss, T["max_loss"]):
        return out("INS_TRANSPORT_LOSS")
    if len(recs) < T["min_packets"] and step != "rx_alone":
        return out("INS_TOO_FEW_PACKETS")
    # S9.1 the same recording again
    for c in ctx:
        if is_repeat(recs, c["_recs"]):
            return out("CON_REPEATED_RECORDING", repeat_of=c["step"])
    # S7 emitters
    link_ids = set()
    for c in ctx:
        if c["step"] in ("link_rest", "control", "switches"):
            link_ids |= set(count_ids(c["_recs"])[1])
        elif c["step"] == "bind" and c["facts"].get("bound_identity"):
            link_ids.add(tuple(c["facts"]["bound_identity"]))
    order, n = count_ids(recs)
    kinds = {i[0] for i in order} & {i[0] for i in link_ids}
    if step in ("link_rest", "control", "switches") and kinds and not (set(order) & link_ids):
        return out("CON_FOREIGN_EMITTER")
    main = pick_main(recs, link_ids) if recs else None
    own = [r for r in recs if identity(r) == main]
    if len(order) > 1:
        facts["flags"].append("SECONDARY_EMITTER_PRESENT")
    facts["main_identity"] = list(main) if main else None
    fixed = p["format"] == "xn297dump-enhanced-text" or bool(caps.get("fixed_channel")) or \
        (p["format"] == "absolute-clock-lines" and len({r["ch"] for r in recs}) <= 1)

    if step == "tx_alone":
        if link_ids and main in link_ids:
            return out("CON_TX_ALONE_LINK_PRESENT")
        return out("VALID")
    if step == "bind":
        runs = []
        for r in recs:
            i = identity(r)
            if not runs or runs[-1] != i:
                runs.append(i)
        regimes = [i for i in dict.fromkeys(runs) if n[i] >= T["min_regime_frames"]]
        tx_ids = set()
        for c in ctx:
            if c["step"] == "tx_alone":
                tx_ids |= set(count_ids(c["_recs"])[1])
        if len(regimes) >= 2:
            return out("VALID", bound_identity=list(regimes[-1]))
        if tx_ids and regimes and regimes[0] in tx_ids:
            return out("INS_BIND_NEVER_BOUND")
        return out("INS_BIND_STARTED_LATE")
    if step == "link_rest":
        mine, secondary, ppos = channel_attribution(own, main[0], True)
        facts.update(own_channels=mine, secondary_channels=secondary, partition_bytes=ppos)
        analysed = [r for r in own if r["ch"] not in secondary]
        mv = moved_bytes(analysed)
        facts["moving_bytes"] = mv
        if len(mv) >= 2:
            return out("CON_REST_MOVEMENT")
        if len(mine) < T["min_channels_hop"]:
            if fixed:
                return out("LIM_FIXED_CHANNEL")
            if len(mine) + len(secondary) >= T["min_channels_hop"]:
                return out("INS_CHANNELS_FROM_OTHER_EMITTER")
            return out("INS_TOO_FEW_CHANNELS")
        basis, dts, disc = intervals(recs, main)
        facts.update(timing_basis=basis, intervals=len(dts), discontinuities=disc)
        if disc and gt(disc, len(dts) + disc, T["max_discontinuity"]):
            return out("INS_TRANSPORT_LOSS")
        if basis == "none":
            return out("LIM_TIMING_NOT_PROVIDED")
        if len(dts) < T["min_intervals"]:
            return out("INS_TOO_FEW_INTERVALS")
        ok, med, near = regular(dts)
        facts.update(median_interval_us=med)
        if not ok:
            return out("LIM_IRREGULAR_SCAN_TIMING")
        return out("VALID")
    if step in ("control", "switches"):
        mv = moved_bytes(own)
        facts["moved_bytes"] = mv
        if not mv:
            return out("INS_NO_MOVEMENT" if step == "control" else "INS_NO_SWITCH_CHANGE")
        for c in ctx:
            if c["step"] == "control" and control and c.get("control") != control and c["facts"].get("moved_bytes") == mv:
                return out("CON_SAME_BYTES_AS_OTHER_CONTROL")
        return out("VALID")
    # rx_alone
    link_frames = sum(n[i] for i in set(order) & link_ids)
    if link_ids and link_frames >= T["min_packets"]:
        return out("CON_RX_ALONE_TX_ON")
    return out("VALID")


def public(res):
    return {k: v for k, v in res.items() if not k.startswith("_")}
