"""Command-line interface for HOPDIAG Protocol Fingerprint Database."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .api import load_database, query_similarity, regenerate_database
from .auto_scan_validator import validate_auto_scan


def main() -> int:
    parser = argparse.ArgumentParser(prog="python3 -m hopdiag_fingerprints.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ext = sub.add_parser("extract", help="Regenerate fingerprint database from upstream MultiProtocol")
    p_ext.add_argument("--upstream-dir", required=True, help="Path to DIY-Multiprotocol-TX-Module checkout")
    p_ext.add_argument("--out-dir", required=True, help="Output directory for JSON/CSV/summary artifacts")

    p_as = sub.add_parser("validate-auto-scan", help="Run AUTO_SCAN_01 validation pipeline")
    p_as.add_argument("--db", default=None, help="Path to protocol_fingerprints.json")
    p_as.add_argument("--log-dir", default=None, help="Optional directory containing AUTO_SCAN_01*.log files")
    p_as.add_argument("--out", default=None, help="Optional output JSON path")

    p_q = sub.add_parser("query", help="Run similarity query from a JSON observation file")
    p_q.add_argument("--obs-json", required=True, help="Path to UnknownCaptureObservation JSON")
    p_q.add_argument("--db", default=None, help="Path to protocol_fingerprints.json")
    p_q.add_argument("--top-k", type=int, default=10)

    args = parser.parse_args()

    if args.cmd == "extract":
        db = regenerate_database(args.upstream_dir, args.out_dir)
        print(json.dumps(db["metadata"], indent=2, sort_keys=True))
        return 0

    if args.cmd == "validate-auto-scan":
        db = load_database(args.db)
        log_dir = Path(args.log_dir) if args.log_dir else None
        res = validate_auto_scan(db, log_dir=log_dir)
        out_txt = json.dumps(res, indent=2, sort_keys=True) + "\n"
        if args.out:
            Path(args.out).write_text(out_txt, encoding="utf-8")
        else:
            print(out_txt)
        return 0

    if args.cmd == "query":
        db = load_database(args.db)
        obs = json.loads(Path(args.obs_json).read_text(encoding="utf-8"))
        res = query_similarity(obs, db=db, top_k=args.top_k)
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
