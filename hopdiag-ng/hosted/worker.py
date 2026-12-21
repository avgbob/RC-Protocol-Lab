#!/usr/bin/env python3
"""Claim queued analysis jobs and run the existing Python analyzers.

This process does not open a serial port. Start it beside server.py --no-worker
when the API and the worker are separate containers sharing the store directory.
"""

from __future__ import annotations

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import jobs  # noqa: E402
import ops  # noqa: E402
from store import Store  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Hosted analysis worker")
    parser.add_argument("--root", default=os.environ.get("HOSTED_ROOT", os.path.join(os.getcwd(), "hosted-data")))
    parser.add_argument("--timeout", type=int, default=int(os.environ.get("HOSTED_TIMEOUT", "180")))
    parser.add_argument("--once", action="store_true", help="run queued jobs that are already waiting, then exit")
    args = parser.parse_args()
    store = Store(
        args.root,
        max_running=int(os.environ.get("HOSTED_MAX_RUNNING", "2")),
        queue_limit=int(os.environ.get("HOSTED_QUEUE_LIMIT", "8")),
        max_store_bytes=int(os.environ.get("HOSTED_MAX_STORE_BYTES", str(512 << 20))),
    )
    recovered = store.recover_abandoned()
    ops.write_heartbeat(args.root, min_interval=0)
    if args.once:
        ran = jobs.drain(store, args.timeout)
        print("worker ran %d job(s); recovered %d" % (ran, recovered))
        return
    jobs.loop(store, args.timeout, lambda: False, on_idle=lambda: ops.write_heartbeat(args.root))


if __name__ == "__main__":
    main()
