#!/usr/bin/env python3
"""Summarise one or more consolidated-recorder capture directories.

Prints integrity, loss attribution, firmware timing counters, and the host-observed drain rate
of backlog bursts (acceptance U-1). A burst is the data that arrives after a host-side pause:
it starts with the first chunk after an inter-chunk gap >= --pause-ms and ends at the last chunk
before the next gap > --burst-gap-ms. Only bursts of >= --min-bytes are rated.

    py -3 analyze_capture.py .\\captures\\B2-pause-1
"""
import argparse
import json
from pathlib import Path


def bursts(chunks, pause_ms, burst_gap_ms, min_bytes):
    out = []
    i = 1
    while i < len(chunks):
        if (chunks[i]["t"] - chunks[i - 1]["t"]) * 1000 >= pause_ms:
            j = i
            total = chunks[i]["length"]
            while j + 1 < len(chunks) and (chunks[j + 1]["t"] - chunks[j]["t"]) * 1000 <= burst_gap_ms:
                j += 1
                total += chunks[j]["length"]
            span = chunks[j]["t"] - chunks[i]["t"]
            if total >= min_bytes and span > 0:
                out.append({"start_s": chunks[i]["t"], "bytes": total, "seconds": round(span, 4),
                            "bytes_per_s": round(total / span)})
            i = j + 1
        else:
            i += 1
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("captures", nargs="+", type=Path)
    ap.add_argument("--pause-ms", type=float, default=150.0)
    ap.add_argument("--burst-gap-ms", type=float, default=20.0)
    ap.add_argument("--min-bytes", type=int, default=2000)
    a = ap.parse_args()
    for cap in a.captures:
        meta = json.loads((cap / "summary.json").read_text())
        chunks = [json.loads(l) for l in (cap / "chunks.jsonl").read_text().splitlines() if l.strip()]
        total = sum(c["length"] for c in chunks)
        span = (chunks[-1]["t"] - chunks[0]["t"]) if len(chunks) > 1 else 0
        report = {
            "capture": str(cap), "integrity": meta.get("integrity"), "ended_by": meta.get("ended_by"),
            "identity": meta.get("identity_hex"), "rx": meta.get("rx_number"), "option": meta.get("log_option"),
            "precapture": meta.get("precapture"), "earlier_experiments": meta.get("earlier_experiments"),
            "in_capture_loss": meta.get("in_capture_loss"), "suppressed_by_option1": meta.get("suppressed_by_option1"),
            "tail_verified": meta.get("tail_verified"), "timing": meta.get("timing"),
            "logging_off_windows": meta.get("logging_off_windows"), "a1_tx_completion": meta.get("a1_tx_completion"),
            "host_average_bytes_per_s": round(total / span) if span else None,
            "backlog_bursts": bursts(chunks, a.pause_ms, a.burst_gap_ms, a.min_bytes),
            "stage": meta.get("stage"),
        }
        rates = [b["bytes_per_s"] for b in report["backlog_bursts"]]
        report["U1_backlog_drain_ge_25kBps"] = (min(rates) >= 25_000) if rates else "no burst >= min-bytes"
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
