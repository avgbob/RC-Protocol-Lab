#!/usr/bin/env python3
"""Read-only COM recorder for the option-gate bench image. Sends no serial commands."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
KIT = HERE.parent / "contributor-kit"
sys.path[:0] = [str(KIT / "vendor"), str(KIT)]
from diagnostic import Progress

EXPECTED = "0d42c629ed999226335393dc13789b9d7ff7ea05e3b5ef182fea59bff2aa9512"


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM4")
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--rx", type=int, default=7, choices=range(9))
    parser.add_argument("--option", type=int, default=0, choices=(0, 1))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    import serial  # The preserved kit bundles the Windows pyserial backend.
    if args.seconds < 5 or args.seconds > 600:
        parser.error("--seconds must be 5 through 600")
    image = HERE / "P51_BENCH_OPTION_GATE_UNVALIDATED_AETR.bin"
    if hashlib.sha256(image.read_bytes()).hexdigest() != EXPECTED:
        parser.error("bench image is missing or has the wrong SHA-256")
    args.out.mkdir(parents=True, exist_ok=False)
    progress = Progress("configurable", rx_number=args.rx, log_option=args.option)
    meta = {"port": args.port, "rx_number": args.rx, "log_option": args.option,
            "firmware_sha256": EXPECTED, "started_utc": utc(), "requested_seconds": args.seconds}
    pending = bytearray()
    deadline = time.monotonic() + args.seconds
    try:
        with serial.Serial(args.port, baudrate=115200, timeout=0.2) as connection, \
             (args.out / "usb.raw").open("wb") as raw, \
             (args.out / "events.jsonl").open("w", encoding="utf-8") as events:
            while time.monotonic() < deadline:
                chunk = connection.read(256)
                if not chunk:
                    continue
                raw.write(chunk)
                pending.extend(chunk)
                while b"\n" in pending:
                    line, _, rest = pending.partition(b"\n")
                    pending = bytearray(rest)
                    event = progress.feed(bytes(line) + b"\n")
                    if event:
                        events.write(json.dumps({"host_arrival_utc": utc(), **event}) + "\n")
                if len(pending) > 8192:
                    meta["oversized_fragment"] = True
                    pending.clear()
    except (KeyboardInterrupt, serial.SerialException, OSError) as exc:
        meta["interruption_or_usb_error"] = str(exc)
    if pending:
        (args.out / "trailing_fragment.bin").write_bytes(pending)
        meta["trailing_fragment_bytes"] = len(pending)
    meta["ended_utc"] = utc()
    meta.update(progress.summary())
    if any(key in meta for key in ("oversized_fragment", "interruption_or_usb_error", "trailing_fragment_bytes")):
        meta["integrity"] = "partial"
    (args.out / "summary.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(args.out), "integrity": meta["integrity"],
                      "events": meta["events"], "dropped_events": meta["dropped_events"]}, indent=2))


if __name__ == "__main__":
    main()
