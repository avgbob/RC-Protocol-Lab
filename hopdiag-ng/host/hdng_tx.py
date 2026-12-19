#!/usr/bin/env python3
"""Offline-only reviewed TX workflow. No serial port or hardware commands."""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "hdcoll"), str(HERE / "tx")]
import store
import bridge


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, indent=2, sort_keys=True)
        f.write("\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", required=True)
    parser.add_argument("--collection", required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--analysis", required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    draft = commands.add_parser("handoff")
    draft.add_argument("--out", required=True)
    reviewer = commands.add_parser("review")
    reviewer.add_argument("--handoff", required=True)
    reviewer.add_argument("--expect-handoff-sha256", required=True)
    reviewer.add_argument("--reviewer", required=True)
    reviewer.add_argument("--profile", required=True, choices=[bridge.TEMPLATE])
    reviewer.add_argument("--scope", required=True, choices=[bridge.SCOPE])
    reviewer.add_argument("--out", required=True)
    run = commands.add_parser("simulate")
    run.add_argument("--handoff", required=True)
    run.add_argument("--review", required=True)
    run.add_argument("--unit-host", required=True, help="locally built recording-only sim/unit_host executable")
    run.add_argument("--slots", type=int, default=8)
    args = parser.parse_args(argv)
    session = store.Store(args.store).open(args.collection).session(args.session)
    if args.command == "handoff":
        doc = bridge.handoff(session, args.analysis)
        save(args.out, doc)
        print("Handoff SHA-256", bridge.digest(doc))
    elif args.command == "review":
        doc = load(args.handoff)
        approval = bridge.review(session, args.analysis, doc, args.expect_handoff_sha256, args.reviewer, args.profile, args.scope)
        save(args.out, approval)
        print("Offline review recorded", bridge.digest(approval))
    else:
        tx, events = bridge.simulate(session, args.analysis, load(args.handoff), load(args.review), args.unit_host, args.slots)
        print("SIMULATED", tx.id, len(events), "frames; hardware TX disabled")


if __name__ == "__main__":
    try:
        main()
    except (bridge.Rejected, OSError, KeyError, ValueError) as exc:
        sys.exit("TX refused: " + str(exc))
