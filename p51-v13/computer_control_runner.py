#!/usr/bin/env python3
"""Bench-only, operator-approved P51 aircraft-off A0 sequence. No automatic flashing."""
import argparse
import hashlib
import json
from pathlib import Path
import time
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "contributor-kit" / "vendor"))


class ControlError(RuntimeError):
    pass


def checksum(body):
    value = 0
    for byte in body:
        value ^= byte
    return value


def line_for(seq, command):
    body = f"{seq} {command}".encode("ascii")
    return body + f"*{checksum(body):02X}\n".encode("ascii")


class ControlLink:
    """HOPDIAG 3.x framing with P51-specific readback; retains exact diagnostic bytes."""
    def __init__(self, transport, raw, journal, clock=time.monotonic):
        self.transport, self.raw, self.journal, self.clock = transport, raw, journal, clock
        self.seq = 0
        self.pending = bytearray()
        self.answers = {}

    def pump(self):
        self.pending.extend(self.transport.read(256))
        while b"\n" in self.pending:
            line, _, rest = self.pending.partition(b"\n")
            self.pending = bytearray(rest)
            if line.startswith(b"P,"):
                self.raw.write(line + b"\n")
            elif line.startswith(b"Z,"):
                self.journal.write((line + b"\n").decode("ascii", "replace"))
                body, sep, check = line.rpartition(b"*")
                if not sep or len(check) != 2 or checksum(body) != int(check, 16):
                    continue
                fields = body.decode("ascii").split(",", 4)
                if len(fields) == 5 and fields[2].isdigit():
                    self.answers[int(fields[2])] = (fields[3] == "OK", fields[4])
        if len(self.pending) > 4096:
            # Preserve corruption in the command journal and stop; no unbounded host buffer.
            self.journal.write("# oversized unterminated USB fragment " + self.pending.hex() + "\n")
            raise ControlError("unterminated USB fragment exceeds 4096 bytes")

    def command(self, text, timeout=2.0, retries=3):
        if not text or any(ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _" for ch in text):
            raise ValueError("invalid control command")
        self.seq = self.seq % 65535 + 1
        seq = self.seq
        wire = line_for(seq, text)
        for _ in range(retries + 1):
            self.journal.write("> " + wire.decode("ascii"))
            self.journal.flush()
            self.transport.write(wire)
            end = self.clock() + timeout
            while self.clock() < end:
                self.pump()
                if seq in self.answers:
                    ok, detail = self.answers.pop(seq)
                    if not ok:
                        raise ControlError(f"{text}: {detail}")
                    return detail
        raise ControlError(f"no acknowledgement for {text}")

    def status(self):
        detail = self.command("STATUS")
        try:
            return {k: int(v) for item in detail.split(",") for k, v in [item.split("=", 1)]}
        except (ValueError, TypeError) as exc:
            raise ControlError("invalid STATUS readback") from exc

    def set_verified(self, key, value):
        self.command(f"SET {key} {value}")
        field = "rx" if key == "RX" else "opt"
        observed = self.status()
        if observed.get(field) != value or observed.get("mode") != 1:
            raise ControlError(f"SET {key} {value}: readback mismatch: {observed}")
        return observed


def run_aircraft_off(link, baseline_s, capture_s, clock=time.monotonic, cancel=lambda: False):
    """Run only after a separate operator authorization. RF stays in bind acquisition; no flight packets."""
    if link.command("PING") != "P51_CTRL_1":
        raise ControlError("wrong firmware capability")
    initial = link.status()
    if initial.get("mode") != 0:
        raise ControlError("module already controlled; operator recovery required")
    entered = False
    results = []
    try:
        link.command("ENTER")
        entered = True
        state = link.status()
        if state.get("mode") != 1 or state.get("run") != 0:
            raise ControlError("ENTER readback did not show RF off")
        link.set_verified("RX", 0)
        for option, seconds in ((1, baseline_s), (0, capture_s)):
            link.set_verified("OPT", option)
            link.command("AUTHORIZE")
            link.command(f"RUN {seconds}")
            if link.status().get("run") != 1:
                raise ControlError("RUN readback did not show active experiment")
            end = clock() + seconds
            while clock() < end:
                if cancel():
                    raise ControlError("operator emergency stop")
                link.command("PING", timeout=1.0)
                # A command round trip drains P records. Avoid busy polling on a quiet instrument.
                until = min(end, clock() + .5)
                while clock() < until:
                    if cancel():
                        raise ControlError("operator emergency stop")
                    link.pump()
            link.command("STOP")
            state = link.status()
            if state.get("run") != 0:
                raise ControlError("STOP readback did not show RF off")
            results.append({"option": option, "duration_s": seconds, "stopped": True, "readback": state})
        return results
    finally:
        if entered:
            had_error = sys.exc_info()[0] is not None
            try:
                link.command("STOP", timeout=.5, retries=1)
            except (ControlError, OSError) as exc:
                # Firmware's 2 s watchdog is independent of the host; never report a completed run.
                if not had_error:
                    raise ControlError(f"RF stop was not acknowledged: {exc}") from exc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--baseline-seconds", type=int, default=5)
    ap.add_argument("--capture-seconds", type=int, default=30)
    ap.add_argument("--firmware", type=Path, required=True)
    ap.add_argument("--stop-file", type=Path)
    args = ap.parse_args()
    if not 1 <= args.baseline_seconds <= 60 or not 1 <= args.capture_seconds <= 60:
        ap.error("each run must be 1..60 seconds")
    args.out.mkdir(parents=True, exist_ok=False)
    firmware_hash = hashlib.sha256(args.firmware.read_bytes()).hexdigest()
    import serial
    result = {"port": args.port, "firmware_sha256": firmware_hash,
              "baseline_seconds": args.baseline_seconds, "capture_seconds": args.capture_seconds}
    try:
        with serial.Serial(args.port, baudrate=115200, timeout=.05) as port, \
             (args.out / "usb.raw").open("wb") as raw, \
             (args.out / "control.raw").open("w", encoding="ascii") as journal:
            link = ControlLink(port, raw, journal)
            result["runs"] = run_aircraft_off(link, args.baseline_seconds, args.capture_seconds,
                                                cancel=lambda: bool(args.stop_file and args.stop_file.exists()))
            result["trailing_bytes_hex"] = link.pending.hex()
        sys.path.insert(0, str(Path(__file__).resolve().parent / "contributor-r2-run"))
        import p51_decide
        import r2_evidence
        analysis = p51_decide.analyse(args.out)
        result["analysis"] = analysis
        records, _, _ = r2_evidence.parse_raw((args.out / "usb.raw").read_bytes())
        events = {rec["event"] for rec in records}
        result["outcome"] = ("completed" if analysis["capture_usable"] and
                             {"A0_SEND", "OFF_TIMING", "OFF_COUNTS", "SESSION"} <= events and
                             not result["trailing_bytes_hex"] else "incomplete_evidence")
    except Exception as exc:
        result["outcome"] = "error"
        result["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        (args.out / "control_summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
