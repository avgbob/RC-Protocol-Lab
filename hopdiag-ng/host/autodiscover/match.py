"""Signature matching: similarity prioritises, it never proves identity.
Levels: exact_known (every distinguishing feature observed and equal), consistent_known_incomplete (no
contradiction, some features unobserved), related_variant (family features equal,
a distinguishing feature differs), compatible_framing (only PHY/framing agree), no_match. Unobserved features are
listed, never assumed equal."""
from __future__ import annotations

import glob
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def load():
    sigs = []
    for p in sorted(glob.glob(os.path.join(HERE, "signatures", "*.json"))):
        d = json.load(open(p))
        for e in d["entries"]:
            sigs.append({**d["common"], **e, "family": d["family"], "db_file": os.path.basename(p)})
    return sigs


def _pat(pattern, payload: bytes):
    t = pattern.split()
    return len(t) == len(payload) and all(x == "??" or int(x, 16) == b for x, b in zip(t, payload))


def match(obs: dict, sigs=None):
    """obs: phy {rate, scrambled, crc, enhanced}, addresses [hex], bind_channel, bind_payloads [hex],
    data_payloads [hex], period_us, packets_per_dwell, reply_latency_us"""
    sigs = sigs or load()
    out = []
    for s in sigs:
        agree, differ, unobserved = [], [], []

        def cmp(name, ok, observed):
            if observed is None:
                unobserved.append(name)
            elif ok:
                agree.append(name)
            else:
                differ.append(name)
        phy = obs.get("phy") or {}
        framing_ok = phy.get("rate") == s["phy"]["rate"] and phy.get("scrambled") == s["phy"]["scrambled"]
        cmp("phy", framing_ok, phy or None)
        cmp("enhanced", phy.get("enhanced") == s["enhanced"], phy.get("enhanced"))
        cmp("bind_address", s["bind_address"] in obs.get("addresses", []), obs.get("bind_seen"))
        cmp("bind_channel", obs.get("bind_channel") == s["bind_channel"], obs.get("bind_channel"))
        bp = [bytes.fromhex(x) for x in obs.get("bind_payloads", [])]
        cmp("bind_payload", any(_pat(s["bind_payload_pattern"], p) for p in bp), bp or None)
        dp = [bytes.fromhex(x) for x in obs.get("data_payloads", [])]
        cmp("data_payload", bool(dp) and sum(_pat(s["data_payload_pattern"], p) for p in dp) >= 0.9 * len(dp), dp or None)
        per = obs.get("period_us")
        beacon = bool(obs.get("bind_payloads")) and not obs.get("data_payloads")
        ref = s.get("bind_period_us") if beacon else s["period_us"]
        if ref is None:
            unobserved.append("period")
        else:
            cmp("period", per is not None and abs(per - ref) <= 0.01 * ref, per)
        if "packets_per_dwell" in s and not beacon:
            cmp("packets_per_dwell", obs.get("packets_per_dwell") == s["packets_per_dwell"], obs.get("packets_per_dwell"))
        disc = [x for x in ("bind_payload", "data_payload", "period", "bind_channel", "packets_per_dwell") if x in agree + differ]
        if not framing_ok:
            level = "no_match"
        elif not differ and len(disc) >= 2 and not unobserved:
            level = "exact_known"
        elif not differ and len(disc) >= 2:
            level = "consistent_known_incomplete"      # nothing contradicts it, but features are still unobserved
        elif any(x in agree for x in ("bind_payload", "data_payload", "bind_address")) and differ:
            level = "related_variant"
        else:
            level = "compatible_framing"
        out.append({"signature": s["id"], "level": level, "agree": agree, "differ": differ, "unobserved": unobserved,
                    "evidence_of_signature": s["evidence"], "db": s["db_file"]})
    rank = {"exact_known": 0, "consistent_known_incomplete": 1, "related_variant": 2, "compatible_framing": 3, "no_match": 4}
    out.sort(key=lambda m: (rank[m["level"]], -len(m["agree"]), len(m["differ"]), m["signature"]))
    return out
