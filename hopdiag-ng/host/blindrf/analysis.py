"""Protocol-independent analysis of raw bench captures (`@raw` lines after a preamble-type sync word).

Nothing here knows a manufacturer, chip, address, length or channel plan. The functions only ask:
  * is there bit-synchronous structure (many captures sharing a long bit pattern after the preamble)?
  * which leading bits are constant (a sync word / address candidate)?
  * does the stream repeat with a short period (spread-spectrum chips rather than data bits)?
  * does a standard CRC close a frame consistently across DISTINCT frames, beyond what chance allows for the number
    of decoding configurations tried (false-positive control, see crc_search)?
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict

KEY_BITS = 24


def to_bits(b: bytes) -> list[int]:
    return [(x >> (7 - i)) & 1 for x in b for i in range(8)]


def bits_hex(bits: list[int]) -> str:
    bits = bits[: len(bits) - len(bits) % 8]
    return "".join("%02x" % int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))


def preamble_end(bits: list[int]) -> int:
    """index of the first bit after the leading alternating run (the preamble left after the sync matched)"""
    for i in range(1, len(bits)):
        if bits[i] == bits[i - 1]:
            return i - 1
    return len(bits)


def parse_raw(lines):
    """bench `@raw <time_us> <ch> <hex> rssi=<dBm>` lines -> list of dicts (line number kept as evidence)"""
    out = []
    for n, l in enumerate(lines, 1):
        p = l.split()
        if len(p) >= 4 and p[0] == "@raw":
            try:
                kv = dict(x.split("=", 1) for x in p[4:] if "=" in x)
                out.append({"line": n, "t": int(p[1]), "ch": int(p[2]), "data": bytes.fromhex(p[3]),
                            "rssi": int(kv["rssi"]) if "rssi" in kv else None})
            except ValueError:
                out.append({"line": n, "malformed": l})
    return out


def structure(caps):
    """Clusters captures by the first KEY_BITS bits after the preamble. Random (noise) captures essentially never
    share a 24-bit key (chance per pair 2^-24); a cluster of >= 3 is bit-synchronous structure."""
    good = [c for c in caps if "data" in c]
    keyed = defaultdict(list)
    for c in good:
        b = to_bits(c["data"])
        s = preamble_end(b)
        c["_bits"], c["_start"] = b, s
        if len(b) - s >= KEY_BITS:
            keyed[tuple(b[s:s + KEY_BITS])].append(c)
    ranked = sorted(keyed.items(), key=lambda kv: -len(kv[1]))
    n = len(good)
    chance_pairs = n * (n - 1) / 2 * 2.0 ** -KEY_BITS
    res = {"captures": n, "malformed": len(caps) - n, "keys": len(keyed),
           "top_clusters": [{"key_hex": bits_hex(list(k)), "count": len(v)} for k, v in ranked[:5]],
           "chance_shared_key_pairs": chance_pairs, "structured": False, "members": []}
    for c in good:
        c.setdefault("_start", 0)
    if not ranked or len(ranked[0][1]) < 3:
        # no common bit pattern: still test the captures for a repeating chip code (spreading makes captures that
        # start at random code phases unalignable, but each one repeats with the code period)
        res["periodicity"] = periodicity([dict(c, _start=0) for c in good])
        return res
    key, mem = ranked[0]
    # reference alignment: among clusters that are alignments of the main one, the one that starts EARLIEST in the
    # packet (it keeps the most leading bits, which a frame check may cover)
    for k2, v in ranked[1:]:
        if len(v) < 3:
            continue
        r = v[0]
        for sh in range(1, 33):
            a = r["_start"] + sh
            if a + KEY_BITS <= len(r["_bits"]) and tuple(r["_bits"][a:a + KEY_BITS]) == key:
                key, mem = k2, v
                break
    mem = list(mem)
    trivial = len(set(key)) == 1
    # the same packet can be captured at another bit alignment (the sync matched at a different point of the
    # preamble or inside the packet): a smaller cluster whose bits contain the main key shifted by k bits is the same
    # family. Its members are re-aligned and merged; every alignment is kept on record.
    alignments = [{"shift_bits": 0, "count": len(mem), "key_hex": bits_hex(list(key))}]
    late = []          # captures that start inside the packet (their first bits were not captured)
    ref0 = mem[0]
    for k2, v in ranked:
        if len(v) < 3 or k2 == key:
            continue
        hit = None
        for sh in range(1, 33):
            r = v[0]
            a = r["_start"] + sh
            if a + KEY_BITS <= len(r["_bits"]) and tuple(r["_bits"][a:a + KEY_BITS]) == key:
                hit = ("earlier", sh)            # this cluster starts sh bits BEFORE the main alignment
                break
            b = ref0["_start"] + sh
            if b + KEY_BITS <= len(ref0["_bits"]) and tuple(ref0["_bits"][b:b + KEY_BITS]) == k2:
                hit = ("later", sh)              # this cluster starts sh bits INTO the packet
                break
        if not hit:
            continue
        kind, sh = hit
        if kind == "earlier":
            for c in v:
                c["_alignment_shift"] = sh
                c["_start"] += sh
                mem.append(c)
        else:
            for c in v:
                c["_alignment_shift"] = -sh
            late += v
        alignments.append({"shift_bits": sh if kind == "earlier" else -sh, "count": len(v), "key_hex": bits_hex(list(k2)),
                           "note": "re-aligned and merged" if kind == "earlier" else
                                   "starts inside the packet: counted, kept, not used for bit statistics"})
    # constant prefix inside the cluster: bit positions where >= 90 % of the members agree
    L = min(len(c["_bits"]) - c["_start"] for c in mem)
    const = []
    for p in range(L):
        ones = sum(c["_bits"][c["_start"] + p] for c in mem)
        frac = max(ones, len(mem) - ones) / len(mem)
        if frac < 0.9:
            break
        const.append(1 if ones * 2 >= len(mem) else 0)
    # all clusters with >= 3 members share the constant prefix? (several frame types after one sync word)
    shared = [len(v) for k, v in ranked if len(v) >= 3]
    res.update(structured=not trivial, trivial_key=trivial, members=mem, cluster_share=round(len(mem) / n, 3),
               clusters_ge3=shared, constant_prefix_bits=len(const), constant_prefix_hex=bits_hex(const),
               constant_prefix=const, periodicity=periodicity(mem), alignments=alignments,
               late_alignment_members=late, structured_yield=len(mem) + len(late))
    return res


def periodicity(mem, lags=(16, 32, 64, 128), win=8):
    """mean |2*agreement-1| between bits and the bits `lag` later, over 8-bit windows: ~1 at the period of a
    repeated (possibly inverted) chip code, about 0.27 for independent data bits"""
    out = {}
    for lag in lags:
        vals = []
        for c in mem[:40]:
            b = c["_bits"][c["_start"]:]
            for w0 in range(0, len(b) - lag - win + 1, win):
                agree = sum(b[w0 + i] == b[w0 + lag + i] for i in range(win)) / win
                vals.append(abs(2 * agree - 1))
        out[lag] = round(sum(vals) / len(vals), 3) if vals else None
    cand = [(v, k) for k, v in out.items() if v is not None]
    best = max(cand) if cand else (None, None)
    hit = bool(best[0] and best[0] > 0.8)
    # the smallest lag that repeats is the period (multiples repeat too)
    period = min((k for v, k in cand if v > 0.8), default=None)
    return {"by_lag": out, "spread_spectrum_suspected": hit, "period_bits": period,
            "rule": "mean |2a-1| over 8-bit windows > 0.8 (independent data: ~0.27)"}


# ------------------------------------------------------------------ CRC search with false-positive control
POLYS = [  # (name, width, poly, inits) MSB-first, no final XOR
    ("crc16_0x1021", 16, 0x1021, (0xFFFF, 0x0000, 0x1D0F)),
    ("crc16_0x8005", 16, 0x8005, (0xFFFF, 0x0000)),
    ("crc8_0x07", 8, 0x07, (0xFF, 0x00)),
]
TRANSFORMS = ("plain", "pn9", "inverted")


def pn9_bits(n):
    st, out = 0x1FF, []
    for _ in range((n + 7) // 8):
        byte = st & 0xFF
        out += [(byte >> (7 - i)) & 1 for i in range(8)]
        for _ in range(8):
            fb = ((st >> 5) ^ st) & 1
            st = (st >> 1) | (fb << 8)
    return out[:n]


def binom_tail(n, p, h):
    if h <= 0:
        return 1.0
    return min(1.0, sum(math.comb(n, k) * p ** k * (1 - p) ** (n - k) for k in range(h, n + 1)))


def _transform(bits, s, kind):
    if kind == "plain":
        return bits
    if kind == "inverted":
        return [1 - x for x in bits]
    w = pn9_bits(len(bits) - s)
    return bits[:s] + [a ^ b for a, b in zip(bits[s:], w)]


def crc_search(mem, off_lo=-3, off_hi=64, min_bits=16, max_caps=30, alpha=1e-3, transforms=TRANSFORMS, progress=None):
    """Tries every (CRC polynomial, init, transform, coverage start s, coverage length L) on each DISTINCT capture and
    keeps a configuration ("cell") only if the CRC closes in more distinct frames than chance allows.

    False-positive control:
      * identical captures count once (a coincidence on one copy would otherwise repeat on all copies);
      * for a w-bit CRC one cell passes by accident with p = 2^-w per distinct frame;
      * the number of cells tried (polys x inits x transforms x starts x lengths) is counted, and a cell is
        accepted only if  P(Binomial(n_distinct, p) >= hits) x cells_tried < alpha  (Bonferroni).
    Equivalent cells (an init absorbing constant leading bits) are reported together, not as separate findings."""
    caps, seen = [], set()
    for c in mem:
        k = tuple(c["_bits"][c["_start"]:])
        if k not in seen:
            seen.add(k)
            caps.append(c)
    caps = caps[:max_caps]
    hits = defaultdict(set)
    cells_tried = 0
    for ci, c in enumerate(caps):
        b0, st = c["_bits"], c["_start"]
        n = len(b0)
        for kind in transforms:
            for rel in range(off_lo, off_hi + 1):
                s = st + rel
                if s < 0 or n - s < min_bits + 8:
                    continue
                b = _transform(b0, s, kind)
                for name, w, poly, inits in POLYS:
                    mask, top = (1 << w) - 1, 1 << (w - 1)
                    # windows of w bits ahead (the CRC field candidates)
                    win = 0
                    for i in range(s, min(n, s + w)):
                        win = (win << 1) | b[i]
                    reg = 0
                    contrib = list(inits)            # init's contribution after L data bits (linearity)
                    for i in range(s, n - w):
                        fb = ((reg & top) != 0) ^ b[i]
                        reg = ((reg << 1) & mask) ^ (poly if fb else 0)
                        contrib = [((x << 1) & mask) ^ (poly if x & top else 0) for x in contrib]
                        win = ((win << 1) & mask) | b[i + w]
                        L = i - s + 1
                        if L < min_bits:
                            continue
                        if ci == 0:
                            cells_tried += len(inits)
                        for k, ini in enumerate(inits):
                            if reg ^ contrib[k] == win:
                                hits[(name, ini, kind, rel, L)].add(tuple(b[s:i + 1 + w]))
        if progress:
            progress(ci + 1, len(caps))
    n_distinct = len(caps)
    accepted = []
    for (name, ini, kind, rel, L), contents in hits.items():
        w = 8 if name.startswith("crc8") else 16
        h = len(contents)
        pv = binom_tail(n_distinct, 2.0 ** -w, h) * max(1, cells_tried)
        if h >= 3 and pv < alpha:
            accepted.append({"crc": name, "init": "0x%X" % ini, "transform": kind, "start_rel_bits": rel,
                             "covered_bits": L, "crc_bits": w, "frame_end_rel_bits": rel + L + w,
                             "distinct_frames_closing": h, "distinct_frames": n_distinct,
                             "expected_by_chance": round(n_distinct * 2.0 ** -w, 6), "p_after_bonferroni": pv})
    # group equivalents: same transform family, same CRC field position
    groups = defaultdict(list)
    for a in accepted:
        groups[(a["crc"], a["transform"] if a["transform"] != "pn9" else "pn9@%d" % a["start_rel_bits"],
                a["frame_end_rel_bits"])].append(a)
    out = []
    for k, g in groups.items():
        g.sort(key=lambda a: (-a["distinct_frames_closing"], -a["start_rel_bits"]))
        rep = dict(g[0])
        rep["equivalent_configurations"] = [{"start_rel_bits": a["start_rel_bits"], "init": a["init"]} for a in g[1:]]
        out.append(rep)
    out.sort(key=lambda a: (-a["distinct_frames_closing"], a["covered_bits"], a["p_after_bonferroni"]))
    # a CRC that closes at frame end E also "closes" one bit later when the bit after the frame happens to be 0 (the
    # register shifted by one): overlapping configurations with the same CRC are kept as shadows of the best one
    kept, shadows = [], []
    for a in out:
        if any(a["crc"] == k["crc"] and abs(a["frame_end_rel_bits"] - k["frame_end_rel_bits"]) < a["crc_bits"] for k in kept):
            shadows.append(a)
        else:
            kept.append(a)
    out = kept
    for k in kept:
        k["shadows"] = [{"frame_end_rel_bits": a["frame_end_rel_bits"], "distinct_frames_closing": a["distinct_frames_closing"]}
                        for a in shadows if a["crc"] == k["crc"] and abs(a["frame_end_rel_bits"] - k["frame_end_rel_bits"]) < a["crc_bits"]]
    return {"distinct_frames": n_distinct, "cells_tried": cells_tried, "alpha": alpha,
            "candidates_with_any_hit": len(hits), "accepted": out,
            "rule": "accept if P(Binom(distinct, 2^-w) >= hits) * cells_tried < alpha and hits >= 3"}


def frames_with(cell, caps):
    """apply an accepted CRC configuration to captures; returns validated frames (covered bits, transform applied)"""
    out = []
    w = cell["crc_bits"]
    name = cell["crc"]
    poly = next(p for n_, _, p, _ in POLYS if n_ == name)
    ini = int(cell["init"], 16)
    for c in caps:
        if "data" not in c:
            continue
        b0 = c.get("_bits") or to_bits(c["data"])
        st = c.get("_start", preamble_end(b0))
        s = st + cell["start_rel_bits"]
        L = cell["covered_bits"]
        if s < 0 or s + L + w > len(b0):
            continue
        b = _transform(b0, s, cell["transform"])
        reg, mask, top = ini, (1 << w) - 1, 1 << (w - 1)
        for x in b[s:s + L]:
            fb = ((reg & top) != 0) ^ x
            reg = ((reg << 1) & mask) ^ (poly if fb else 0)
        crc = int("".join(map(str, b[s + L:s + L + w])), 2)
        if reg == crc:
            out.append({**{k: v for k, v in c.items() if not k.startswith("_")}, "covered": b[s:s + L]})
    return out


def byte_fields(frames, skip_bits=0):
    """per-byte behaviour of validated frames (time order): constant / counter-like / discrete / varying"""
    rows = []
    if not frames:
        return rows
    L = min(len(f["covered"]) for f in frames) - skip_bits
    nb = L // 8
    fr = sorted(frames, key=lambda f: f["t"])
    for i in range(nb):
        vals = [int("".join(map(str, f["covered"][skip_bits + 8 * i: skip_bits + 8 * i + 8])), 2) for f in fr]
        d = Counter(vals)
        steps = Counter((b - a) & 0xFF for a, b in zip(vals, vals[1:]))
        step, sc = steps.most_common(1)[0] if steps else (0, 0)
        kind = ("constant" if len(d) == 1 else
                "counter_like" if step and sc >= 0.6 * (len(vals) - 1) else
                "discrete" if len(d) <= 4 else "varying")
        rows.append({"byte": i, "kind": kind, "distinct": len(d), "min": min(vals), "max": max(vals),
                     "most_common": ["%02x" % v for v, _ in d.most_common(3)], "step": step if kind == "counter_like" else None})
    return rows


def period_estimate(times):
    """repeat period from arrival times on ONE clock. Packets closer than 1.5 x the shortest interval belong to one
    dwell; the period is measured between dwell STARTS (first packet of each dwell): the smallest start-to-start
    interval, every interval divided by its integer multiple (missed dwells). Returns mean, standard error, and the
    spacing inside a dwell."""
    t = sorted(set(times))
    iv = [b - a for a, b in zip(t, t[1:])]
    if len(iv) < 3:
        return None
    # dwell boundary: well below the typical long interval (robust to a few odd short intervals, e.g. a reply or
    # a duplicate capture, and to missed dwells, which only add multiples)
    srt = sorted(iv)
    q75 = srt[(3 * len(srt)) // 4]
    thr = 0.6 * min(x for x in srt if x >= 0.5 * q75)
    starts = [t[0]] + [b for a, b in zip(t, t[1:]) if b - a > thr]
    if len(starts) < 3:
        return None
    mn = min(iv)
    siv = [b - a for a, b in zip(starts, starts[1:])]
    T0 = min(siv)
    samples = []
    for x in siv:
        k = round(x / T0)
        if k >= 1 and abs(x / k - T0) < 0.03 * T0:
            samples.append(x / k)
    if len(samples) < 2:
        return None
    m = sum(samples) / len(samples)
    sd = (sum((x - m) ** 2 for x in samples) / (len(samples) - 1)) ** 0.5
    short = [x for x in iv if x <= thr]
    return {"period_us": m, "se_us": sd / len(samples) ** 0.5, "sd_us": sd, "n": len(samples),
            "packets_per_dwell": round(len(t) / len(starts), 2), "shortest_interval_us": mn,
            "within_dwell_us": (sorted(short)[len(short) // 2] if short else None)}
