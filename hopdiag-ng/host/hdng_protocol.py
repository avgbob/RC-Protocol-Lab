#!/usr/bin/env python3
"""Produce an offline protocol candidate assessment or passive evidence requirements."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "hdcoll"), str(HERE / "tx")]
import store
import bridge
import protocol_spec

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("store", "collection", "session", "analysis", "out"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--profile", choices=protocol_spec.PROFILES, required=True)
    parser.add_argument("--previous-report", help="reassess an earlier spec against this frozen analysis")
    args = parser.parse_args()
    try:
        session = store.Store(args.store).open(args.collection).session(args.session)
        if args.previous_report:
            previous = json.loads(Path(args.previous_report).read_text(encoding="utf-8"))
            bridge.require(previous["selected_profile"] == args.profile, "previous report profile mismatch")
            report = protocol_spec.reassess(previous, session, args.analysis)
        else:
            report = protocol_spec.assess(session, args.analysis, args.profile)
        with Path(args.out).open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2, sort_keys=True)
        print(report["decision"], len(report["missing_information"]), "missing protocol properties")
    except (bridge.Rejected, ValueError, OSError, KeyError) as exc:
        sys.exit("TX assessment refused: " + str(exc))
