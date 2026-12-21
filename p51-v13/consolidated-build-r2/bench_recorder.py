#!/usr/bin/env python3
"""Read-only COM recorder for the consolidated P51 bench image. Sends no serial commands.

Differences from the option-gate recorder:
  * uses diagnostic.ConsolidatedProgress (SESSION/EPOCH markers, periodic LOG_TIMING/LOG_COUNTS,
    passive A1 completion, pre-capture / earlier-experiment / in-capture / suppressed / tail
    accounting);
  * after --seconds it keeps reading for up to --drain-seconds until the capture tail is verified
    (every record queued at a LOG_METRICS marker has arrived); lines after that point are kept in
    usb.raw and counted, not classified;
  * writes per-chunk host arrival times (chunks.jsonl) so host-side throughput can be measured.
"""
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
from diagnostic import ConsolidatedProgress  # noqa: E402

IMAGE = "P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin"
EXPECTED = (HERE / "EXPECTED_SHA256.txt").read_text().split()[0] if (HERE / "EXPECTED_SHA256.txt").exists() else None


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", default="COM4")
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--drain-seconds", type=float, default=5.0)
    parser.add_argument("--rx", type=int, default=7, choices=range(10))
    parser.add_argument("--option", type=int, default=0, choices=(0, 1))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--stop-file", type=Path, help="request graceful operator cancellation without losing the tail")
    parser.add_argument("--pause", action="append", default=[], metavar="SECONDS:MS",
                        help="stop reading for MS milliseconds at SECONDS after start (host backpressure test); repeatable")
    parser.add_argument("--skip-hash", action="store_true", help="only for host-side replay; never on the bench")
    args = parser.parse_args()
    if args.seconds < 5 or args.seconds > 1800:
        parser.error("--seconds must be 5 through 1800")
    image = HERE / IMAGE
    digest = hashlib.sha256(image.read_bytes()).hexdigest() if image.exists() else None
    if not args.skip_hash and (EXPECTED is None or digest != EXPECTED):
        parser.error(f"bench image {IMAGE} is missing or its SHA-256 differs from EXPECTED_SHA256.txt")
    import serial  # bundled Windows pyserial backend in contributor-kit/vendor
    pauses = sorted((float(p.split(":")[0]), float(p.split(":")[1]) / 1000.0) for p in args.pause)
    args.out.mkdir(parents=True, exist_ok=False)
    progress = ConsolidatedProgress("configurable", rx_number=args.rx, log_option=args.option)
    meta = {"recorder": "consolidated-1", "port": args.port, "rx_number": args.rx, "log_option": args.option,
            "firmware_sha256": digest, "started_utc": utc(), "requested_seconds": args.seconds,
            "host_pauses": [{"at_s": a, "ms": round(d * 1000)} for a, d in pauses]}
    pending = bytearray()
    t0 = time.monotonic()
    deadline = t0 + args.seconds
    drain_deadline = deadline + args.drain_seconds
    ended_by = "drain_timeout"
    after_end_lines = 0
    stopped = False
    operator_cancelled = False
    try:
        with serial.Serial(args.port, baudrate=115200, timeout=0.05) as connection, \
             (args.out / "usb.raw").open("wb") as raw, \
             (args.out / "chunks.jsonl").open("w", encoding="utf-8") as chunks, \
             (args.out / "events.jsonl").open("w", encoding="utf-8") as events:
            print(f"Recording {args.port} for {args.seconds} s (RX{args.rx:02d}, option {args.option}). Ctrl+C stops early.")
            offset = 0
            while time.monotonic() < drain_deadline:
                if args.stop_file and args.stop_file.exists() and not operator_cancelled:
                    operator_cancelled = True
                    deadline = time.monotonic()
                    drain_deadline = deadline + args.drain_seconds
                    ended_by = "operator_stop"
                if pauses and time.monotonic() - t0 >= pauses[0][0]:
                    time.sleep(pauses.pop(0)[1])          # deliberate host backpressure
                chunk = connection.read(256)
                now = time.monotonic()
                if chunk:
                    raw.write(chunk)
                    chunks.write(json.dumps({"t": round(now - t0, 6), "offset": offset, "length": len(chunk)}) + "\n")
                    offset += len(chunk)
                    pending.extend(chunk)
                while b"\n" in pending:
                    line, _, rest = pending.partition(b"\n")
                    pending = bytearray(rest)
                    if stopped:
                        after_end_lines += 1
                        continue
                    event = progress.feed(bytes(line) + b"\n")
                    if event:
                        events.write(json.dumps({"host_t": round(now - t0, 6), **event}) + "\n")
                    if now >= deadline and progress.tail_verified:
                        stopped = True
                        ended_by = "tail_verified"
                if stopped and now >= deadline:
                    break
                if now >= deadline and args.option == 1:
                    ended_by = "logging_disabled"
                    break
                if len(pending) > 8192:
                    meta["oversized_fragment"] = True
                    pending.clear()
    except KeyboardInterrupt as exc:
        meta["interrupted"] = "keyboard"
        ended_by = "interrupted"
    except (serial.SerialException, OSError) as exc:
        meta["usb_error"] = str(exc)
        ended_by = "usb_error"
    if pending:
        (args.out / "trailing_fragment.bin").write_bytes(pending)
        meta["trailing_fragment_bytes"] = len(pending)
    meta.update({"ended_utc": utc(), "ended_by": ended_by, "operator_cancelled": operator_cancelled,
                 "lines_after_capture_end": after_end_lines})
    meta.update(progress.summary())
    if ended_by in ("usb_error", "interrupted") or meta.get("oversized_fragment"):
        meta["integrity"] = "partial"
    elif operator_cancelled:
        meta["integrity"] = "incomplete_evidence"
    (args.out / "summary.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    short = {k: meta.get(k) for k in ("integrity", "ended_by", "identity_hex", "events", "precapture", "in_capture_loss",
                                      "suppressed_by_option1", "tail_verified", "timing", "logging_off_windows",
                                      "a1_tx_completion", "stage")}
    print(json.dumps({"out": str(args.out), **short}, indent=2))


if __name__ == "__main__":
    main()
