"""Blind search for TI-style FEC framing (rate-1/2 K=3 (7,5) convolutional code, 4x4 bit interleaving, PN9 whitening,
trailing CRC-16) in aligned family captures, with a fast pass and an exhaustive fallback.

Decoding reuses Grok's validated decoder (vendored unmodified: hopdiag_fingerprints.decoders.cc2500_fec, RC-Protocol-Lab
7523828) and CRC routine (hopdiag_fingerprints.decoders.checksums.crc16). What is added here is the SEARCH:

  * unknown CRC prefix / init / xorout are SOLVED, not enumerated. A CRC over (unknown prefix + payload) equals a CRC
    over the payload with an unknown init; the CRC is affine in its init (CRC_I(d) = CRC_0(d) xor M_len(I), M_len an
    invertible 16x16 GF(2) matrix). Each decoded frame therefore yields the init it requires; a true configuration
    gives the SAME init on every distinct frame (and any constant xorout folds into it), a wrong one gives random inits.
  * a Viterbi path-error screen (protocol independent): correctly aligned frames decode with ~0 path errors, wrong
    alignments with >= ~10 % of coded bits (measured); the screen threshold is 5 %, and it only decides which
    configurations are examined further, never acceptance.
  * acceptance with false-positive control: h distinct frames sharing one init among n distinct frames;
    P <= C(n, h) * 2^(-16 (h-1)) (union bound), times the number of configurations the PASS tried (Bonferroni);
    accepted if h >= 3 and the product < alpha.
  * fast pass: offsets near the end of the family's constant run (where a coded block follows an address/sync) and
    near the start; exhaustive pass: every bit offset. Both: every even coded length that fits, both PN9 bit orders,
    CRC-16 polynomials 0x1021 / 0x8005, MSB-first and reflected, big- and little-endian CRC field.
  search_with_fallback() runs the fast pass and, if nothing is accepted, the exhaustive pass, before a decode is
  declared unresolved.
"""
from __future__ import annotations

import math
import os
import sys
import time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "third_party")]
from hopdiag_fingerprints.decoders.cc2500_fec import decode_cc2500_fec_interleaved  # noqa: E402  (Grok, reused)
from hopdiag_fingerprints.decoders.checksums import crc16  # noqa: E402  (Grok, reused)

FAMILY = "ti_fec_pn9_interleaved"
CRC_VARIANTS = [  # (name, poly, reflected)
    ("crc16_0x1021", 0x1021, False), ("crc16_0x8005", 0x8005, False),
    ("crc16_0x1021_reflected", 0x1021, True), ("crc16_0x8005_reflected", 0x8005, True),
]
VITERBI_SCREEN = 0.05


def _bytes(bits):
    bits = bits[: len(bits) - len(bits) % 8]
    return bytes(int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))


# ---------------------------------------------------------------- init solving over GF(2)
_INV = {}


def _crc(d, poly, init, refl):
    return crc16(d, poly=poly, init=init, xorout=0, refin=refl, refout=refl)


def _inverse(n, poly, refl):
    """inverse of M_n: init -> CRC_init(zeros_n) xor CRC_0(zeros_n), as 16 row bitmasks (cached)"""
    key = (n, poly, refl)
    if key in _INV:
        return _INV[key]
    z = bytes(n)
    base = _crc(z, poly, 0, refl)
    cols = [_crc(z, poly, 1 << k, refl) ^ base for k in range(16)]          # column k = M e_k
    # Gauss-Jordan on [M | I] with rows as bitmasks of the 16 output bits
    rows = []
    for r in range(16):
        m = 0
        for k in range(16):
            if (cols[k] >> r) & 1:
                m |= 1 << k
        rows.append([m, 1 << r])
    for c in range(16):
        piv = next((i for i in range(c, 16) if (rows[i][0] >> c) & 1), None)
        if piv is None:
            _INV[key] = None
            return None
        rows[c], rows[piv] = rows[piv], rows[c]
        for i in range(16):
            if i != c and (rows[i][0] >> c) & 1:
                rows[i] = [rows[i][0] ^ rows[c][0], rows[i][1] ^ rows[c][1]]
    _INV[key] = [rows[k][1] for k in range(16)]          # init bit k = parity(inv[k] & vector)
    return _INV[key]


def solve_init(payload, crc_rx, poly, refl):
    inv = _inverse(len(payload), poly, refl)
    if inv is None:
        return None
    v = crc_rx ^ _crc(payload, poly, 0, refl)
    return sum(((bin(inv[k] & v).count("1") & 1) << k) for k in range(16))


# ---------------------------------------------------------------- search
def _offsets(const_bits, max_off, mode):
    if mode == "exhaustive":
        return list(range(0, max_off + 1))
    s = set(range(0, min(16, max_off) + 1)) | set(range(max(0, const_bits - 64), min(max_off, const_bits + 8) + 1))
    return sorted(s)


def _pvalue(n, h, configs):
    if h < 2:
        return 1.0
    try:
        return min(1.0, math.comb(n, h) * 2.0 ** (-16 * (h - 1)) * max(1, configs))
    except OverflowError:
        return 0.0


def on_air_vectors(members, sync_bits=None):
    """Frames as on-air bits for the search. Captures taken after a configured sync word (anchored) start where the
    device stopped matching; the coded block may begin INSIDE that sync (found on hardware: 'sync cfcfcfcf' is the
    address shifted by one bit and consumed the block's first bit). So anchored captures are searched as
    sync bits + capture bits; key-aligned captures from their key start."""
    if sync_bits:
        return [list(sync_bits) + list(c["_bits"]) for c in members]
    return [c["_bits"][c["_start"]:] for c in members]


def _spread(items, k):
    """up to k items evenly spread over the list (a capture window often starts with the controls at rest: the first
    captures can all carry the same frame)"""
    if len(items) <= k:
        return list(items)
    step = len(items) / float(k)
    return [items[int(i * step)] for i in range(k)]


def select_evidence(frames, k, times=None, step=8):
    """Deterministic, diversity-aware choice of k evidence frames from distinct captures (in capture order).

    Captures are grouped into content CLASSES by their first differing region: two captures are in one class when
    they agree on every 8-bit window up to the first window where the set of captures as a whole varies the most
    (a coarse signature of the frame type / changed fields). Selection then
      1. takes one representative of EVERY class, rarest classes first (rare packet types, e.g. a bind-confirm seen
         3 times in 1,736 frames, are never left out by sampling),
      2. takes the captures at TRANSITIONS: the first capture after the class changes in time order (startup, bind,
         control changes),
      3. fills the remainder round-robin across classes, so repeated neutral traffic cannot crowd out the rest.
    No protocol-specific rule: classes come from the captured bits only."""
    n = len(frames)
    if n <= k:
        return list(range(n))
    L = min(len(v) for v in frames)
    W = max(1, min(L // step, 48))
    # per-window variability over all captures
    var = []
    for w in range(W):
        seg = set(tuple(v[w * step:(w + 1) * step]) for v in frames)
        var.append(len(seg))
    sig_windows = sorted(range(W), key=lambda w: (-var[w], w))[:6]
    sig = [tuple(tuple(v[w * step:(w + 1) * step]) for w in sorted(sig_windows)) for v in frames]
    classes = defaultdict(list)
    for i, sg in enumerate(sig):
        classes[sg].append(i)
    order = sorted(classes.values(), key=lambda idx: (len(idx), idx[0]))
    chosen, seen = [], set()

    def take(i):
        if i not in seen and len(chosen) < k:
            seen.add(i)
            chosen.append(i)
    for idx in order:                                   # 1. every class, rarest first
        take(idx[0])
    seq = sorted(range(n), key=lambda i: (times[i] if times else i))
    for a, b in zip(seq, seq[1:]):                      # 2. transitions in time order
        if sig[a] != sig[b]:
            take(b)
    pos = {id(idx): 0 for idx in order}                 # 3. round-robin over classes
    while len(chosen) < k:
        progressed = False
        for idx in order:
            p = pos[id(idx)]
            while p < len(idx) and idx[p] in seen:
                p += 1
            pos[id(idx)] = p
            if p < len(idx):
                take(idx[p])
                progressed = True
            if len(chosen) >= k:
                break
        if not progressed:
            break
    return sorted(chosen)


def search(vecs, const_bits=0, mode="fast", alpha=1e-3, min_coded=6, max_coded=128, screen_frames=6,
           max_frames=400, deadline_s=None, known_inits=None):
    """vecs: aligned family frames as bit lists (identical ones are reduced to one). Screening uses a few frames;
    evidence uses up to max_frames distinct captures spread over the whole set. Returns accepted configurations,
    configurations decoding cleanly but without enough distinct content, the number tried, and timing."""
    t0 = time.monotonic()
    seen, frames = set(), []
    for v in vecs:
        k = tuple(v)
        if k not in seen:
            seen.add(k)
            frames.append(list(v))
    sel = select_evidence(frames, max_frames)
    frames = [frames[i] for i in sel]
    n = len(frames)
    out = {"mode": mode, "distinct_frames": n, "configs_tried": 0, "examined": 0, "accepted": [], "truncated": False,
           "clean_but_unvalidated": []}
    if n == 0:
        return out
    # search bound from a ROBUST capture length (the length at least 20 % of frames reach), not the shortest one:
    # a window mixing capture lengths (the session changed rxraw) otherwise hides blocks the long captures contain.
    # Frames too short for a configuration are skipped for it individually.
    lens = sorted((len(v) for v in frames), reverse=True)
    L = lens[max(0, int(0.2 * len(lens)) - 1)] if len(lens) >= 5 else lens[-1]
    max_off = L - 8 * min_coded
    if max_off < 0:
        out["note"] = "captures shorter than the smallest coded block (%d bits)" % (8 * min_coded)
        return out
    cand = []
    for o in _offsets(const_bits, max_off, mode):
        for nb in range(min_coded, min(max_coded, (L - o) // 8) + 1, 2):
            for rev in (True, False):
                cand.append((o, nb, rev))
    out["configs_tried"] = len(cand) * len(CRC_VARIANTS) * 2       # x CRC variants x field byte order
    hits = []
    for o, nb, rev in cand:
        if deadline_s and time.monotonic() - t0 > deadline_s:
            out["truncated"] = True
            break
        # screen: decode the first frames; stop after 3 consecutive high-path-error frames
        good, bad_run, dec = [], 0, []
        longf = [v for v in frames if len(v) >= o + 8 * nb]
        for v in _spread(longf, screen_frames):
            fr = decode_cc2500_fec_interleaved(_bytes(v[o:o + 8 * nb]), pn9_bit_reversed=rev)
            if fr is None:
                bad_run += 1
            elif fr.viterbi_errors <= VITERBI_SCREEN * 8 * nb:
                good.append(fr)
                bad_run = 0
            else:
                bad_run += 1
            if bad_run >= 3 and not good:
                break
        if len(good) < min(2, len(longf)) or not longf:
            continue
        out["examined"] += 1
        # decode every frame for this configuration
        pts = []
        for v in longf:
            fr = decode_cc2500_fec_interleaved(_bytes(v[o:o + 8 * nb]), pn9_bit_reversed=rev)
            if fr is not None and fr.viterbi_errors <= VITERBI_SCREEN * 8 * nb:
                pts.append((bytes(fr.plaintext), fr.viterbi_errors))
        # evidence counts DISTINCT DECODED PLAINTEXTS: raw captures that differ only outside the block decode to the
        # same plaintext, and identical plaintexts solve to identical inits whatever the configuration (found on the
        # real startup beacons: a wrong 26-byte block 'validated' 60/60 that way)
        upt = {}
        for pt, ve in pts:
            upt.setdefault(pt, ve)
        pts = list(upt.items())
        for name, poly, refl in CRC_VARIANTS:
            for endian in ("big", "little"):
                inits = Counter()
                ex = {}
                for pt, ve in pts:
                    if len(pt) < 3:
                        continue
                    rx = (pt[-2] << 8 | pt[-1]) if endian == "big" else (pt[-1] << 8 | pt[-2])
                    i = solve_init(pt[:-2], rx, poly, refl)
                    if i is not None:
                        inits[i] += 1
                        ex.setdefault(i, []).append(pt)
                if not inits:
                    continue
                init, h = inits.most_common(1)[0]
                all_inits = [fs_i for fs_i, c_ in inits.items() for _ in range(c_)]
                hits.append({"o": o, "nb": nb, "rev": rev, "crc": name, "poly": poly, "refl": refl, "endian": endian,
                             "init": init, "h": h, "decoded": len(pts), "n_pt": len(pts), "examples": ex[init][:3],
                             "all_inits": all_inits,
                             "viterbi_errors_max": max((ve for pt, ve in pts), default=None)})
    clean = {}
    for hh in hits:
        if hh["n_pt"] < 3 and hh["viterbi_errors_max"] is not None and hh["viterbi_errors_max"] <= 2:
            k = (hh["o"], hh["nb"], hh["rev"])
            clean.setdefault(k, {"offset_bits": hh["o"], "coded_bytes": hh["nb"], "pn9_bit_reversed": hh["rev"],
                                 "distinct_plaintexts": hh["n_pt"],
                                 "note": "decodes with <= 2 path errors but too few distinct plaintexts to validate "
                                         "a check (identical frames): not a decoding failure"})
    out["clean_but_unvalidated"] = list(clean.values())[:4]
    # a check init established by ANOTHER acquisition (same family / leading bits) is a pre-specified hypothesis:
    # h distinct plaintexts matching it by chance has P <= C(n, h) 2^(-16 h) per configuration
    for hh in hits:
        ki = (known_inits or {}).get((hh["poly"], hh["refl"], hh["endian"]))
        if ki is None or hh["h"] >= 3:
            continue
        hk = sum(1 for pt in hh["all_inits"] if pt == ki)
        try:
            pk = min(1.0, math.comb(hh["n_pt"], hk) * 2.0 ** (-16 * hk) * max(1, out["configs_tried"]))
        except OverflowError:
            pk = 0.0
        if hk >= 1 and pk < alpha:
            out["accepted"].append({
                "family": FAMILY, "offset_bits": hh["o"], "coded_bytes": hh["nb"], "plaintext_bytes": hh["nb"] // 2,
                "pn9_bit_reversed": hh["rev"], "crc": hh["crc"], "crc_poly": "0x%04X" % hh["poly"],
                "crc_reflected": hh["refl"], "crc_field": hh["endian"], "effective_init": "0x%04X" % ki,
                "distinct_frames_valid": hk, "distinct_plaintexts": hh["n_pt"], "distinct_frames": n,
                "p_after_bonferroni": pk, "validated_with_known_init": True,
                "examples": [e.hex() for e in hh["examples"]], "viterbi_errors_max": hh["viterbi_errors_max"]})
    for hh in hits:
        p = _pvalue(hh["n_pt"], hh["h"], out["configs_tried"])
        if hh["h"] >= 3 and p < alpha:
            out["accepted"].append({
                "family": FAMILY, "offset_bits": hh["o"], "coded_bytes": hh["nb"], "plaintext_bytes": hh["nb"] // 2,
                "pn9_bit_reversed": hh["rev"], "crc": hh["crc"], "crc_poly": "0x%04X" % hh["poly"],
                "crc_reflected": hh["refl"], "crc_field": hh["endian"], "effective_init": "0x%04X" % hh["init"],
                "distinct_frames_valid": hh["h"], "distinct_plaintexts": hh["n_pt"], "distinct_frames": n,
                "p_after_bonferroni": p,
                "examples": [e.hex() for e in hh["examples"]], "viterbi_errors_max": hh["viterbi_errors_max"]})
    # keep the strongest; among equals prefer the longest block (a longer block that closes contains the shorter)
    out["accepted"].sort(key=lambda a: (-a["distinct_frames_valid"], a["p_after_bonferroni"], -a["coded_bytes"]))
    out["elapsed_s"] = round(time.monotonic() - t0, 2)
    return out


def known_init_table(cells):
    """{(poly, reflected, field): effective init} from accepted configurations of other acquisitions"""
    return {(int(c["crc_poly"], 16), c["crc_reflected"], c["crc_field"]): int(c["effective_init"], 16) for c in cells}


def search_with_fallback(vecs, const_bits=0, alpha=1e-3, deadline_s=None, **kw):
    """fast pass; if nothing is accepted, the exhaustive pass, before a decode is declared unresolved"""
    fast = search(vecs, const_bits, "fast", alpha, deadline_s=deadline_s, **kw)
    if fast["accepted"]:
        fast["fallback_used"] = False
        return {"result": fast, "passes": [fast]}
    full = search(vecs, const_bits, "exhaustive", alpha, deadline_s=deadline_s, **kw)
    full["fallback_used"] = True
    return {"result": full, "passes": [fast, full]}


def prefix_link(cell, prefix_bits, std_inits=(0xFFFF, 0x0000, 0x1D0F), max_bytes=8):
    """Which observed bits before the coded block explain the solved init: CRC_std(prefix[-k:]) == effective init for
    some standard init and k whole bytes (MSB-first CRCs only). Identifies what the CRC covers."""
    if cell.get("crc_reflected"):
        return None
    poly = int(cell["crc_poly"], 16)
    eff = int(cell["effective_init"], 16)
    pb = list(prefix_bits)
    for k in range(0, max_bytes + 1):
        if 8 * k > len(pb):
            break
        pre = _bytes(pb[len(pb) - 8 * k:]) if k else b""
        for s in std_inits:
            if _crc(pre, poly, s, False) == eff:
                return {"covered_prefix_bytes": k, "prefix_hex": pre.hex(), "standard_init": "0x%04X" % s}
    return None


def decode_frames(cell, aligned):
    """apply an accepted FEC configuration to aligned captures (dicts with _bits/_start): CRC-valid plaintexts"""
    out = []
    o, nb, rev = cell["offset_bits"], cell["coded_bytes"], cell["pn9_bit_reversed"]
    poly, refl, eff = int(cell["crc_poly"], 16), cell["crc_reflected"], int(cell["effective_init"], 16)
    for c in aligned:
        v = c["_bits"][c["_start"]:]
        if len(v) < o + 8 * nb:
            continue
        fr = decode_cc2500_fec_interleaved(_bytes(v[o:o + 8 * nb]), pn9_bit_reversed=rev)
        if fr is None:
            continue
        pt = bytes(fr.plaintext)
        rx = (pt[-2] << 8 | pt[-1]) if cell["crc_field"] == "big" else (pt[-1] << 8 | pt[-2])
        if _crc(pt[:-2], poly, eff, refl) == rx:
            bits = [(b >> (7 - i)) & 1 for b in pt[:-2] for i in range(8)]
            out.append({k: v_ for k, v_ in c.items() if not k.startswith("_")} | {"covered": bits, "plaintext": pt})
    return out
