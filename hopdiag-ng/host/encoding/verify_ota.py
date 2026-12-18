#!/usr/bin/env python3
"""Receive-only over-the-air verification with the Sonoff (mpm-v2 bench, unmodified firmware).

Compares a capture transcript (mpm_bench_capture.py / HOPDIAG transcript) against a profile: every captured frame is
decoded with the profile's framing (reused decoder), classified as one of the profile's expected frame kinds (exact
plaintext match against frames generated from the profile for the given control states), and the timing is
measured (slot period, duplicates per slot, duplicate spacing) on the dongle's clock.

  python verify_ota.py <capture transcript> [--profile <json>] [--controls throttle=0,steering=128 ...]
                       [--rssi-min -70]

Exit code 0 only if: >= 1 decoded frame, every decoded frame matches an expected frame, and the measured period /
spacing are within tolerance of the profile. Unknown-but-valid frames are reported (never silently accepted)."""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, ".."), os.path.join(HERE, "..", "blindrf")]
from encoding.profile import Profile, default_profile_path  # noqa: E402
from encoding import primitives as P  # noqa: E402
import analysis as an  # noqa: E402


def captures(path, rssi_min):
    sync, ch, out, nbytes = None, None, [], None
    for l in open(path, encoding="utf-8", errors="replace"):
        p = l.rstrip("\n").split(" ", 3)
        body = p[3] if len(p) == 4 and p[2] in ("<", ">") else l.strip()
        d = p[2] if len(p) == 4 and p[2] in ("<", ">") else ("<" if l.startswith("@") else ">")
        if d == ">":
            w = body.split()
            if w and w[0] == "sync":
                sync = w[1]
            elif w and w[0] == "ch":
                ch = int(w[1])
            elif w and w[0] == "rxraw" and len(w) > 1:
                nbytes = int(w[1])
        elif body.startswith("@raw"):
            w = body.split()
            kv = dict(x.split("=", 1) for x in w[4:] if "=" in x)
            if int(kv.get("rssi", -127)) > rssi_min:
                out.append({"t": int(w[1]), "ch": int(w[2]) if w[2].isdigit() else ch, "sync": sync, "hex": w[3],
                            "rssi": int(kv.get("rssi", -127)), "capture_bytes": nbytes or len(w[3]) // 2})
    return out


def min_capture_bytes(profile, sync_hex):
    """shortest rxraw length that still holds the coded block after a configured sync: the address bytes the sync
    did not consume + the coded block (derived from the profile, not fixed)"""
    addr = bytes.fromhex(profile.raw["phy"]["address_hex"])
    sync_bytes = len(bytes.fromhex(sync_hex))
    coded = 2 * (profile.raw["framing"]["plaintext_bytes"] + 2)
    return max(0, len(addr) - sync_bytes) + coded + 1          # +1 byte margin for a 1-bit-shifted sync


def coded_block(sync_hex, raw_hex, address, nbytes=30):
    """on-air bits = configured sync + captured bits; the block follows the address's repeated tail"""
    bits = (an.to_bits(bytes.fromhex(sync_hex)) if sync_hex else []) + an.to_bits(bytes.fromhex(raw_hex))
    tail = [int(x) for x in "".join("{:08b}".format(b) for b in address)][-24:]
    hits = [i for i in range(0, min(80, len(bits) - 24) + 1) if bits[i:i + 24] == tail]
    if not hits:
        return None
    run = [hits[0]]
    for i in hits[1:]:
        if i - run[-1] == 8:
            run.append(i)
        else:
            break
    j = run[-1] + 24
    if len(bits) - j < 8 * nbytes:
        return None
    return bytes(int("".join(map(str, bits[j + 8 * k:j + 8 * k + 8])), 2) for k in range(nbytes))


def timing(times, dup_hint):
    """slot period from the engine's robust estimator (typical start-to-start interval); duplicate spacing = median of
    intervals inside a slot; measured on ALL CRC-valid frames (content does not matter for timing)"""
    t = sorted(set(times))
    if len(t) < 6:
        return None
    pe = an.period_estimate(t)
    if not pe:
        return None
    iv = [b - a for a, b in zip(t, t[1:])]
    short = [x for x in iv if x < 0.6 * pe["period_us"]] if dup_hint else []
    return {"period_us": round(pe["period_us"], 1), "period_se_us": round(pe["se_us"], 2),
            "duplicate_spacing_us": statistics.median(short) if short else None,
            "frames_per_slot": pe["packets_per_dwell"], "off_grid_intervals": pe.get("start_intervals_off_grid"),
            "intervals_not_on_grid_note": "reported, not modelled (e.g. the unexplained ~5450 us intervals)"}


REARM_US = 200     # ASSUMED receiver re-arm time after a raw capture (not measured on this dongle)


def verify(path, profile, control_states, rssi_min=-70, tol_us=60, rearm_us=REARM_US):
    spec = profile.spec(inner=True)
    expected = {}
    for kind in ("bind_unpaired", "bind_paired"):
        expected[profile.frame(kind)["plaintext"]] = kind
    for cs in control_states:
        expected[profile.frame("operational", cs, init_window=True)["plaintext"]] = "operational %s" % cs
    caps = captures(path, rssi_min)
    res = {"captures_above_rssi": len(caps), "decoded": 0, "matched": {}, "valid_but_unexpected": {},
           "undecodable": 0, "times": {}}
    for c in caps:
        blk = coded_block(c["sync"], c["hex"], spec.address)
        if blk is None:
            res["undecodable"] += 1
            continue
        d = P.decode_block(blk, spec)
        if not d.get("outer_ok"):
            res["undecodable"] += 1
            continue
        res["decoded"] += 1
        res["times"].setdefault(c["ch"], []).append(c["t"])
        k = expected.get(d["plaintext"])
        if k:
            res["matched"][k] = res["matched"].get(k, 0) + 1
        else:
            h = d["plaintext"].hex()
            res["valid_but_unexpected"][h] = res["valid_but_unexpected"].get(h, 0) + 1
    sched = profile.raw["schedule"]["operational"]
    res["timing"] = {ch: timing(ts, sched["duplicates"] > 1) for ch, ts in res["times"].items()}
    res_times = res.pop("times")
    # what this capture configuration can observe: one capture occupies the receiver for its own airtime; a second
    # frame starting earlier than that (a duplicate) cannot be captured
    rate = profile.raw["phy"]["rate_bps"]
    cb = max((c["capture_bytes"] for c in caps), default=0)
    busy_us = cb * 8 * 1e6 / rate
    res["observability"] = {"capture_bytes": cb, "capture_busy_us": round(busy_us),
                            "assumed_rearm_us": rearm_us,
                            "duplicate_observable": bool(sched["duplicates"] > 1 and
                                                         busy_us + rearm_us < sched["duplicate_spacing_us"]),
                            "note": "re-arm time is an ASSUMPTION (unmeasured); slot_coverage shows the slots actually "
                                    "caught"}
    tm = {ch: v for ch, v in res["timing"].items() if v}
    for ch, v in tm.items():
        exp_slots = None
        ts = sorted(res_times[ch])
        if len(ts) > 1:
            exp_slots = (ts[-1] - ts[0]) / sched["period_us"] + 1
            v["slot_coverage"] = round(v.get("slots_seen", len(set(round((t - ts[0]) / sched["period_us"]) for t in ts))) / exp_slots, 3)
    per_ok = all(v["period_us"] and abs(v["period_us"] - sched["period_us"]) <= tol_us for v in tm.values()) if tm else False
    if res["observability"]["duplicate_observable"]:
        sp_ok = all(v["duplicate_spacing_us"] and abs(v["duplicate_spacing_us"] - sched["duplicate_spacing_us"]) <= tol_us
                    for v in tm.values()) if tm else False
    else:
        sp_ok = "NOT OBSERVABLE with %d-byte captures (%d us busy + %d us assumed re-arm >= %s us spacing)" % (
            cb, busy_us, rearm_us, sched["duplicate_spacing_us"]) if sched["duplicates"] > 1 else True
    res["expected"] = {"period_us": sched["period_us"], "duplicates": sched["duplicates"],
                       "duplicate_spacing_us": sched["duplicate_spacing_us"], "channels": sched["channels"]}
    res["pass"] = {"frames_decoded": res["decoded"] > 0, "all_decoded_frames_expected": not res["valid_but_unexpected"],
                   "period_within_tol": per_ok, "duplicate_spacing_within_tol": sp_ok}
    hard = [v for v in res["pass"].values() if not isinstance(v, str)]
    res["verdict"] = ("PASS" if all(hard) else "FAIL") + ("" if all(not isinstance(v, str) for v in res["pass"].values())
                                                         else " (with items not observable in this configuration)")
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("capture")
    ap.add_argument("--profile", default=default_profile_path())
    ap.add_argument("--controls", action="append", default=[],
                    help="expected control state, e.g. throttle=0,steering=128 (repeat for several)")
    ap.add_argument("--rssi-min", type=int, default=-70)
    a = ap.parse_args()
    states = [dict((kv.split("=")[0], int(kv.split("=")[1])) for kv in s.split(",")) for s in a.controls] or \
             [{"throttle": 0, "steering": 128}]
    r = verify(a.capture, Profile.load(a.profile), states, a.rssi_min)
    print(json.dumps(r, indent=1, default=str))
    sys.exit(0 if r["verdict"].startswith("PASS") else 1)


if __name__ == "__main__":
    main()
