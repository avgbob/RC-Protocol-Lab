#!/usr/bin/env python3
"""
Reproducible parser of primary SGF22-family stock captures in RC-Protocol-Lab:
extracts verified bind/flight packet layouts, sequence counters, CRC8 verification,
raw OTA timing summaries, and exact chance probabilities for the mod-4 traversal rule.
"""
import json
import re
import statistics
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
STOCK_DIR = REPO_ROOT / "research/UPSTREAM_MOD4_CENSUS/NEWLY_RECOVERED_PRIMARY_CAPTURES/in_family_stock"
F35_DIR = REPO_ROOT / "research/UPSTREAM_MOD4_CENSUS/NEWLY_RECOVERED_PRIMARY_CAPTURES/user_own_f35_public_attachments"

def crc8_smbus(data):
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (((crc << 1) ^ 0x07) & 0xFF) if (crc & 0x80) else ((crc << 1) & 0xFF)
    return crc

# Format 1: Header / AUTO summary / F35 raw log:
#   [RX: 12345us] [1M] C=24 [Enhanced pid=1] S=Y A= 55 08 00 B1 FD P(9)= F0 ...
HDR_RE = re.compile(
    r"(?:RX:\s*(\d+)us\s+)?(?:1M\s+)?C=(\d+)\s+(?:Enhanced\s+pid=(\d+)\s+)?S=([YN])\s+A=\s*([0-9A-Fa-f ]+?)\s+P\((\d+)\)=\s*([0-9A-Fa-f ]+)"
)
# Format 2: XN297Dump AUTO fixed-channel stream:
#   RX on channel: 21, Time:  1550us P: 1B BA 1F 61 04 7F 80 7A 04 00 42 10
STREAM_RE = re.compile(
    r"RX on channel:\s*(\d+),\s*Time:\s*(\d+)us\s+P:\s*([0-9A-Fa-f ]+)"
)

def parse_capture(path):
    text = path.read_text(errors="replace")
    hdr_pkts = []
    stream_pkts = []
    for line in text.splitlines():
        m = HDR_RE.search(line)
        if m:
            plen = int(m.group(6))
            pbytes = m.group(7).strip().upper().split()
            if len(pbytes) == plen:
                hdr_pkts.append({
                    "ts": int(m.group(1)) if m.group(1) else None,
                    "ch": int(m.group(2)),
                    "pid": int(m.group(3)) if m.group(3) else None,
                    "addr": m.group(5).strip().upper(),
                    "plen": plen,
                    "bytes": pbytes,
                })
            continue
        m2 = STREAM_RE.search(line)
        if m2:
            pbytes = m2.group(3).strip().upper().split()
            if len(pbytes) >= 3:
                stream_pkts.append({
                    "ch": int(m2.group(1)),
                    "dt": int(m2.group(2)),
                    "plen": len(pbytes),
                    "bytes": pbytes,
                })
    return hdr_pkts, stream_pkts

def summarize_capture(path):
    hdr_pkts, stream_pkts = parse_capture(path)
    out = {"hdr_packet_count": len(hdr_pkts), "stream_packet_count": len(stream_pkts)}

    # Header summaries
    hdr_groups = {}
    for p in hdr_pkts:
        k = (p["addr"], p["plen"], p["bytes"][0], p["pid"] is not None)
        hdr_groups.setdefault(k, []).append(p)
    out["header_groups"] = []
    for (addr, plen, b0, enh), plist in sorted(hdr_groups.items(), key=lambda x: -len(x[1]))[:5]:
        ts_list = [p["ts"] for p in plist if p["ts"] is not None]
        dts = [ts_list[i] - ts_list[i-1] for i in range(1, len(ts_list)) if 500 <= ts_list[i] - ts_list[i-1] <= 60000]
        intra = [d for d in dts if d < 5000]
        inter = [d for d in dts if d >= 5000]
        out["header_groups"].append({
            "addr": addr, "plen": plen, "b0": b0, "enhanced": enh, "count": len(plist),
            "sample": " ".join(plist[0]["bytes"]),
            "intra_median_us": round(statistics.median(intra), 1) if intra else None,
            "inter_median_us": round(statistics.median(inter), 1) if inter else None,
        })

    # Stream summaries (XN297Dump AUTO fixed-channel Time: delta stream)
    if stream_pkts:
        by_len_b0 = {}
        for p in stream_pkts:
            k = (p["plen"], p["bytes"][0])
            by_len_b0.setdefault(k, []).append(p)
        top_k, top_list = max(by_len_b0.items(), key=lambda x: len(x[1]))
        # Separate intra-dwell (<6000 us, >0) vs inter-tour (>=10000 us, <70000 us)
        intra = [p["dt"] for p in top_list if 500 <= p["dt"] < 6000]
        inter = [p["dt"] for p in top_list if 10000 <= p["dt"] < 70000]
        # Count dwell lengths (runs separated by dt >= 10000 us)
        dwells = []
        cur = 0
        for p in top_list:
            if p["dt"] >= 10000 or p["dt"] == 0:
                if cur > 0:
                    dwells.append(cur)
                cur = 1
            elif 500 <= p["dt"] < 6000:
                cur += 1
        if cur > 0:
            dwells.append(cur)
        dwell_mode = statistics.mode(dwells) if dwells else None
        est_tour = None
        if intra and inter and dwell_mode:
            est_tour = round((dwell_mode - 1) * statistics.median(intra) + statistics.median(inter), 1)
        elif inter and not intra:
            est_tour = round(statistics.median(inter), 1)
        # Sequence byte (byte 1) deltas across consecutive packets
        seq_vals = [int(p["bytes"][1], 16) for p in top_list[:20]]
        trailers = sorted(set(" ".join(p["bytes"][-2:]) for p in top_list))[:5]
        out["stream_summary"] = {
            "dominant_plen": top_k[0],
            "dominant_b0": top_k[1],
            "dominant_count": len(top_list),
            "channels_seen": sorted(set(p["ch"] for p in top_list))[:8],
            "trailers_last2": trailers,
            "sample": " ".join(top_list[0]["bytes"]),
            "seq_byte1_first12_hex": [f"{x:02X}" for x in seq_vals[:12]],
            "intra_count": len(intra),
            "intra_median_us": round(statistics.median(intra), 1) if intra else None,
            "inter_count": len(inter),
            "inter_median_us": round(statistics.median(inter), 1) if inter else None,
            "dwell_pkts_mode": dwell_mode,
            "est_full_tour_us": est_tour,
            "est_slot_us": round(est_tour / 4.0, 1) if est_tour else None,
        }
    return out

def chance_probabilities():
    return {
        "null_single_cycle_prob": round(1/6, 6),
        "retrospective_3_stock_non_f35_non_1f61_all_match_p": round((1/6)**3, 6),
        "retrospective_2_direct_only_t28_cx10_all_match_p": round((1/6)**2, 6),
        "prospective_4_f35_rx_declared_tests_all_match_p": round((1/6)**4, 6),
        "combined_7_non_derivation_observations_all_match_p": round((1/6)**7, 8),
        "caveat": "Retrospective stock corroboration includes only sel 0 (1F 61, known prior) and sel 3 (T28, J20, CX10); sel 1 and sel 2 have 0 independent non-F35 raw stock captures."
    }

def main():
    files = {
        "SG_F22_1F61": STOCK_DIR / "1097_19523986_TX+airplane+VV.txt",
        "SG_F22_2ADE": STOCK_DIR / "944_15003015_new.3.txt",
        "KF700_J20_000B": STOCK_DIR / "1097_19524056_J20TX+Plane+6v.txt",
        "FMS_T28_0DB6_Dump3": STOCK_DIR / "655_31052922_Dump.3.-.all.controls.moved.once.Id.txt",
        "FMS_T28_0DB6_Dump5": STOCK_DIR / "655_31069818_Dump.5.-.only.TX.powered.on.txt",
        "SGF22_CX10_4CD7": STOCK_DIR / "542_hexwell_GiornoMessed_AUTO_dump.txt",
        "F35_TX1_080092_AUTO": F35_DIR / "1231_36495742_TX1_080092_XN297Dump_AUTO_2026-10-02.1.txt",
        "F35_TX2_0800B1_AUTO": F35_DIR / "1231_36495741_TX2_0800B1_XN297Dump_AUTO_2026-12-16.1.txt",
    }
    results = {k: summarize_capture(p) for k, p in files.items() if p.exists()}
    crc_checks = {
        "F35_TX1_080092": {"input": "55 08 00 92", "crc8_smbus": f"{crc8_smbus([0x55,0x08,0x00,0x92]):02X}"},
        "F35_TX2_0800B1": {"input": "55 08 00 B1", "crc8_smbus": f"{crc8_smbus([0x55,0x08,0x00,0xB1]):02X}"},
        "F35_RX50_2F006A": {"input": "55 2F 00 6A", "crc8_smbus": f"{crc8_smbus([0x55,0x2F,0x00,0x6A]):02X}"},
    }
    out = {"captures": results, "crc8_checks": crc_checks, "mod4_chance_probabilities": chance_probabilities()}
    out_path = Path(__file__).resolve().parent.parent / "data" / "family_packets_and_timing.json"
    out_path.write_text(json.dumps(out, indent=2) + "\n")
    print(f"Wrote {out_path}")
    for k, v in results.items():
        ss = v.get("stream_summary")
        if ss:
            print(f"  {k:20s}: stream={ss['dominant_count']:5d} len={ss['dominant_plen']:2d} b0={ss['dominant_b0']} dwell={ss['dwell_pkts_mode']} intra={ss['intra_median_us']} inter={ss['inter_median_us']} tour={ss['est_full_tour_us']} slot={ss['est_slot_us']} tr={ss['trailers_last2']}")
        else:
            hg = v["header_groups"][0] if v["header_groups"] else {}
            print(f"  {k:20s}: hdr={v['hdr_packet_count']:5d} len={hg.get('plen')} b0={hg.get('b0')} intra={hg.get('intra_median_us')} inter={hg.get('inter_median_us')}")

if __name__ == "__main__":
    main()
