"""Command-line entry point for the HOPDIAG deterministic discovery engine."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .benchmark import run_benchmark_suite
from .f35_replay import run_f35_discovery_replay
from .fixtures_builder import build_all_fixtures
from .reconcile_freq import run_reconciliation


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="hopdiag-discovery",
        description="Deterministic mathematical discovery and adaptive experiment-planning engine for HOPDIAG.",
    )
    parser.add_argument(
        "command",
        choices=("build-fixtures", "replay-f35", "benchmark", "reconcile-freq", "run-all"),
        help="Action to execute.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Root directory of research/HOPDIAG_DETERMINISTIC_DISCOVERY.",
    )
    args = parser.parse_args(argv)
    root: Path = args.root

    if args.command in ("build-fixtures", "run-all"):
        build_all_fixtures(root)

    if args.command in ("replay-f35", "run-all"):
        corpus = root / "fixtures" / "historical" / "f35_sgf22_corpus.json"
        if not corpus.exists():
            build_all_fixtures(root)
        rep = run_f35_discovery_replay(corpus)
        out = root / "benchmarks" / "f35_replay_results.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        if args.command == "replay-f35":
            print(json.dumps(rep, indent=2, sort_keys=True))

    if args.command in ("benchmark", "run-all"):
        summary = run_benchmark_suite(root / "benchmarks")
        if args.command == "benchmark":
            print(json.dumps(summary["by_planner"], indent=2, sort_keys=True))

    if args.command in ("reconcile-freq", "run-all"):
        rec = run_reconciliation()
        out = root / "benchmarks" / "freq_reconciliation.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        if args.command == "reconcile-freq":
            print(json.dumps(rec, indent=2, sort_keys=True))

    if args.command == "run-all":
        print("Completed build-fixtures, replay-f35, benchmark, and reconcile-freq.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
