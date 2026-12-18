#!/usr/bin/env python3
"""Regenerates the evidence files of this handoff package from the hash-checked capture corpora in the repository
(receive-only captures; nothing is transmitted):

  evidence/observed_frames.json   every distinct valid frame: decoded plaintext, coded block, checks, sources
  evidence/timing.json            per capture segment and frame family: interval distributions, window structure
  evidence/sources.json           every capture file used, with SHA-256 of its content

  python build_evidence.py            (run from this folder inside the repository)"""
import json
import os
import statistics
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "..", "..")
sys.path[:0] = [HERE, os.path.join(REPO, "host", "passive"), os.path.join(REPO, "host", "blindrf"),
                os.path.join(REPO, "host", "third_party")]
import codec as C  # noqa: E402
import corpus as cp  # noqa: E402
import emitters as EM  # noqa: E402
from hopdiag_fingerprints.decoders.cc2500_fec import decode_cc2500_fec_interleaved as fast_decode  # noqa: E402

CORPORA = ["20261218", "20261218_live_blind1", "20261218_rx_identity"]
ANCHOR = C._bits(bytes.fromhex("E7E7E7"))
MAX_PER_SEGMENT = 3000


def classify(pt):
    if pt[1:3] == b"\xCA\xDE":
        return "receiver"
    if pt[9:12] == b"\xED\xED\xED":
        return "tx_bind_unpaired"
    if all(x <= 83 for x in pt[5:9]) and pt[9:12] != b"\x00\x20\x60":
        return "tx_bind_paired"
    return "tx_operational"


def find_block(sync_hex, data):
    bits = C._bits(bytes.fromhex(sync_hex or "")) + C._bits(data)
    for i in range(0, min(96, len(bits) - 24)):
        if bits[i:i + 24] == ANCHOR and len(bits) - i - 24 >= 240:
            blk = C._bytes(bits[i + 24:i + 264])
            fr = fast_decode(blk, pn9_bit_reversed=True)
            if fr is None:
                continue
            pt = bytes(fr.plaintext)
            if C.outer_check(pt[:13]) == pt[13:15]:
                return pt, fr.viterbi_errors, blk
    return None, None, None


def main():
    frames = {}
    timing = []
    sources = []
    for name in CORPORA:
        root = os.path.join(REPO, "tests", "acceptance_corpus", name)
        man, segs = cp.load_corpus(root)
        for s in man["sources"]:
            sources.append({"corpus": name, "id": s["id"], "path": "tests/acceptance_corpus/%s/%s" % (name, s["path"]),
                            "sha256_content": s["sha256"], "provenance": s.get("provenance")})
        for seg in segs:
            if seg.kind != "rxraw":
                continue
            per = defaultdict(list)
            n = 0
            for e in seg.events:
                p = e.split()
                if p[0] != "@raw" or len(p) < 4:
                    continue
                n += 1
                if n > MAX_PER_SEGMENT:
                    break
                try:
                    data = bytes.fromhex(p[3])
                except ValueError:
                    continue
                pt, err, blk = find_block(seg.config.get("sync"), data)
                if pt is None:
                    continue
                rssi = int(p[4][5:]) if len(p) > 4 and p[4].startswith("rssi=") else None
                k = pt.hex().upper()
                f = frames.setdefault(k, {"plaintext": k, "kind": classify(pt), "count": 0, "zero_error": 0,
                                          "rssi": [], "sources": {}, "captured_block_hex": None})
                f["count"] += 1
                f["zero_error"] += err == 0
                if rssi is not None:
                    f["rssi"].append(rssi)
                if err == 0 and f["captured_block_hex"] is None:
                    f["captured_block_hex"] = blk.hex().upper()
                ref = "%s/%s#%d (ch %s, sync %s, '%s')" % (name, seg.source, seg.index, seg.config.get("ch"),
                                                          seg.config.get("sync"), seg.command)
                f["sources"][ref] = f["sources"].get(ref, 0) + 1
                per[k].append(int(p[1]))
            for k, ts in per.items():
                if len(ts) < 30:
                    continue
                ts = sorted(ts)
                iv = [b - a for a, b in zip(ts, ts[1:]) if b > a]
                T0 = EM.base_interval(ts)
                short = sorted(x for x in iv if x < 1.5 * T0) if T0 else []
                w = EM.window_structure(ts, T0) if T0 else None
                q = lambda v, f: v[min(len(v) - 1, int(f * len(v)))] if v else None
                timing.append({"corpus": name, "segment": "%s#%d" % (seg.source, seg.index), "state": seg.config.get("state"),
                               "ch": seg.config.get("ch"), "capture": seg.command, "family": k, "kind": classify(bytes.fromhex(k)),
                               "frames": len(ts), "base_interval_us": T0,
                               "short_interval_us": {"n": len(short), "p10": q(short, .1), "median": q(short, .5),
                                                     "p90": q(short, .9)},
                               "window_structure": {kk: vv for kk, vv in (w or {}).items()}})
    out = []
    for k, f in sorted(frames.items(), key=lambda kv: -kv[1]["count"]):
        pt = bytes.fromhex(k)
        enc = C.encode_block(pt).hex().upper()
        checks = {"outer_crc16_ccitt_over_address": True}
        if f["kind"] == "receiver":
            checks["receiver_additive_pt6"] = C.receiver_additive(pt) == pt[6]
        else:
            checks["inner_crc16_modbus_pt5_12_at_1_12"] = C.crc16_modbus(pt[5:12]) == (pt[1] << 8 | pt[12])
        out.append({**f, "rssi_median": statistics.median(f["rssi"]) if f["rssi"] else None, "rssi": None,
                    "checks": checks, "reencoded_block_hex": enc,
                    "reencoded_equals_captured": f["captured_block_hex"] == enc if f["captured_block_hex"] else None,
                    "fields": {"pt0": "%02X" % pt[0], "pt2_4": pt[2:5].hex().upper(), "pt5_8": list(pt[5:9]),
                               "pt9_11": pt[9:12].hex().upper()}})
    os.makedirs(os.path.join(HERE, "evidence"), exist_ok=True)
    json.dump({"format": "handoff-observed-frames/1", "frames": out}, open(os.path.join(HERE, "evidence", "observed_frames.json"), "w"), indent=1)
    json.dump({"format": "handoff-timing/1", "segments": timing}, open(os.path.join(HERE, "evidence", "timing.json"), "w"), indent=1, default=str)
    json.dump({"format": "handoff-sources/1", "sources": sources}, open(os.path.join(HERE, "evidence", "sources.json"), "w"), indent=1)
    print("%d distinct frames, %d timing records, %d sources" % (len(out), len(timing), len(sources)))
    for f in out[:40]:
        print("%-31s %-17s n=%-6d zero-err=%-6d checks=%s reenc=%s" % (f["plaintext"], f["kind"], f["count"], f["zero_error"],
                                                                     all(f["checks"].values()), f["reencoded_equals_captured"]))


if __name__ == "__main__":
    main()
