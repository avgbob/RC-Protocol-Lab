"""Bridge between HOPDIAG-NG's blind engine and Grok's fingerprint package (vendored unmodified under
host/third_party/hopdiag_fingerprints, RC-Protocol-Lab 7523828).

Two uses, kept apart on purpose:
  * decode_family(): Grok's GENERIC framing decoders (chip-level: TI FEC/PN9 interleaved, nRF24 SB/ESB, XN297,
    HS6200, LT8900, CC2500, A7105, SSV7241/BK2425) as decoding hypotheses inside a run. Same false-positive
    control as the engine's own CRC search: a configuration is accepted only if its check passes on >= 3 DISTINCT
    frames and P(chance) x configurations tried < alpha.
  * match_after_freeze(): the protocol fingerprint database / similarity ranking. This is known-protocol matching,
    so it is only run on a FROZEN blind result (FREEZE.txt verified), never during discovery.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
TP = os.path.join(HERE, "..", "third_party")
sys.path[:0] = [HERE, TP]
import analysis as an  # noqa: E402
from hopdiag_fingerprints.decoders.cc2500_fec import decode_cc2500_fec_interleaved  # noqa: E402
from hopdiag_fingerprints import api as grok_api  # noqa: E402

DB_PATH = os.path.join(TP, "hopdiag_fingerprints_db", "protocol_fingerprints.json")
GENERIC = ["nrf24_sb", "nrf24_esb", "xn297_normal", "xn297_enhanced", "hs6200", "lt8900", "cc2500", "a7105",
           "ssv7241", "bk2425_esb"]


def _bytes(bits):
    bits = bits[: len(bits) - len(bits) % 8]
    return bytes(int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))


def decode_family(frames, const_bits, alpha=1e-3, max_frames=60, fec_lengths=(30, 24, 20, 16, 32, 36, 40)):
    """frames: family captures aligned by the engine (dicts with _bits/_start). const_bits: the family's constant
    prefix length (bits). Returns accepted decoder configurations with their evidence."""
    vecs, seen = [], set()
    for c in frames:
        v = tuple(c["_bits"][c["_start"]:])
        if v not in seen:
            seen.add(v)
            vecs.append(list(v))
    vecs = vecs[:max_frames]
    hits = defaultdict(set)
    tried = 0
    # 1) TI-style FEC + 4x4 interleave + PN9 block: coded block starting at any bit inside / just after the constant
    #    run; the bits before it (up to 40, the leading ones possibly missing from the capture) form the CRC prefix
    for o in list(range(0, min(const_bits, 40) + 9)) + ([const_bits] if const_bits > 48 else []):
        for nb in fec_lengths:
            for miss in range(0, 8):              # leading prefix bits that may not be in the capture
                tried += 2 ** min(miss, 1)
                for v in vecs:
                    if len(v) < o + 8 * nb:
                        continue
                    pre_bits = v[max(0, o - 40 + miss):o] if o >= 8 else []
                    for fill in ([[]] if miss == 0 else [[0] * miss, [1] * miss]):
                        pb = fill + pre_bits
                        if len(pb) % 8:
                            continue
                        fr = decode_cc2500_fec_interleaved(_bytes(v[o:o + 8 * nb]), sync_prefix=_bytes(pb))
                        if fr is not None and fr.crc_ok:
                            hits[("ti_fec_pn9_interleaved", o, nb, miss, tuple(fill))].add(bytes(fr.plaintext))
    # 2) Grok's other generic decoders (they search alignments internally)
    for name in GENERIC:
        tried += 8 * 64              # conservative: 8 bit shifts x up to 64 internal length / mode hypotheses
        for v in vecs:
            try:
                res = grok_api.decode_bitstream(_bytes(v), name)
            except Exception:
                res = []
            for fr in res or []:
                if getattr(fr, "crc_ok", False):
                    pl = getattr(fr, "payload", None) or getattr(fr, "plaintext", None) or b""
                    hits[(name,)].add(bytes(pl))
    n = len(vecs)
    acc = []
    for k, contents in hits.items():
        h = len(contents)
        p = 2.0 ** -16
        tail = sum(math.comb(n, j) * p ** j * (1 - p) ** (n - j) for j in range(h, n + 1)) if h <= n else 0.0
        pv = min(1.0, tail * max(1, tried))
        if h >= 3 and pv < alpha:
            acc.append({"decoder": k[0], "config": list(k[1:]), "distinct_frames_valid": h, "distinct_frames": n,
                        "p_after_bonferroni": pv, "examples": [c.hex() for c in list(contents)[:3]]})
    acc.sort(key=lambda a: (-a["distinct_frames_valid"], a["p_after_bonferroni"]))
    return {"distinct_frames": n, "configurations_tried": tried, "accepted": acc[:6],
            "source": "Grok hopdiag_fingerprints 7523828 (vendored, unmodified)"}


def match_after_freeze(run_dir, observation):
    """Known-protocol similarity ranking, refused unless the blind run is frozen and intact."""
    rows = [l for l in open(os.path.join(run_dir, "FREEZE.txt"), encoding="utf-8").read().splitlines()[3:] if l.strip()]
    for l in rows:
        h, p = l.split("  ", 1)
        if hashlib.sha256(open(os.path.join(run_dir, p), "rb").read()).hexdigest() != h:
            raise SystemExit("frozen run altered (%s): no matching" % p)
    db = json.load(open(DB_PATH, encoding="utf-8"))
    rep = grok_api.query_similarity(observation, db=db, top_k=8)
    return {"label": "POST-FREEZE known-protocol matching (fingerprint database); not part of the blind result",
            "freeze_sha256": hashlib.sha256(open(os.path.join(run_dir, "FREEZE.txt"), "rb").read()).hexdigest(),
            "observation": observation, "report": rep}
