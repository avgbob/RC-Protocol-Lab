#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyserial>=3.5"]
# ///
"""mpm_bench.py with capture-to-file (HOPDIAG-NG addition, see CAPTURE below; everything else is upstream's
mpm-v2 tools/bench/mpm_bench.py at 2d370b0, unchanged in behaviour when --log is not given).

Host side of the bench mode of the MULTI-Module (Multiprotocol/_Bench.ino,
branch mpm-bench) and of mpm-v2 (src/core/bench.c), see docs/bench.md.

Any device speaking the same line protocol can be driven by this tool, so the
same commands work against a 4-in-1 module and a CC2652 based module.
PORT can be a device or "mpm" / "cc" / "v2" (the default is "mpm"): $MPM_PORT /
$CC_PORT / $V2_PORT, else the first STM32duino USB serial / the first XDS110
port (LaunchPad UART) / the first CH343 port (MPM v2 USB-C, CC2652 UART0).

  mpm_bench.py ports                         list candidate serial ports
  mpm_bench.py [-p PORT] shell               interactive console
  mpm_bench.py [-p PORT] run FILE            run a command file ('#' comments)
  mpm_bench.py [-p PORT] exec CMD [CMD...]   run commands, e.g. exec "preset frskyd" "ch 10" "rx 20"

CAPTURE (HOPDIAG-NG addition):
  mpm_bench_capture.py -p COM7 --log capture.log shell
  Every line in both directions goes to the file as it happens, with time stamps, while the terminal shows the
  same as before: commands sent, @ok/@err answers, every @rx/@raw/@... event (CRC, RSSI, foff exactly as the
  dongle printed them), the dongle's debug lines and reset messages. Each record is flushed at once (and synced
  to disk every 0.5 s and at exit), so Ctrl+C or a closed window loses nothing already received.
  Record: <UTC ISO time> <host monotonic ns> <dir> <text>   dir: > sent, < received, M marker, # session note
  Markers: a shell line starting with "!" (or "mark ") is written to the file as an operator marker and is NOT
  sent to the dongle, e.g.  ! flight mode 2, sticks centred
  An existing file is never overwritten: the next free name "capture (1).log", "capture (2).log", ... is used.
"""

from __future__ import annotations

import argparse
import os
import queue
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

try:
    import serial
except ImportError:          # run from outside the mpm-v2 checkout: use its bundled pyserial ($MPMV2_DIR or ../../lib)
    for _d in (os.environ.get("MPMV2_DIR", ""), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")):
        if _d and os.path.isdir(os.path.join(_d, "lib", "pyserial")):
            sys.path.insert(0, os.path.join(_d, "lib", "pyserial"))
            break
    import serial
from serial.tools import list_ports

MAPLE_VID = 0x1EAF  # STM32duino bootloader and USB serial
XDS110 = (0x0451, 0xBEF3)  # LaunchPad debugger, its first port is the UART
CH343 = (0x1A86, 0x55D3)  # MPM v2 USB serial (CH343P on UART0)


class BenchError(Exception):
    pass


class CaptureLog:
    """Append-only, line-buffered capture file; every record flushed immediately, fsync every 0.5 s and at close."""

    def __init__(self, path: str):
        self.path = self._free_name(path)
        self.f = open(self.path, "x", encoding="utf-8", newline="\n", buffering=1)
        self.lock = threading.Lock()
        self._last_sync = time.monotonic()

    @staticmethod
    def _free_name(path: str) -> str:
        if not os.path.exists(path):
            return path
        base, ext = os.path.splitext(path)
        n = 1
        while os.path.exists(f"{base} ({n}){ext}"):
            n += 1
        return f"{base} ({n}){ext}"

    def write(self, direction: str, text: str):
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        with self.lock:
            if self.f.closed:
                return
            self.f.write(f"{now} {time.monotonic_ns()} {direction} {text}\n")
            self.f.flush()
            if time.monotonic() - self._last_sync > 0.5:
                os.fsync(self.f.fileno())
                self._last_sync = time.monotonic()

    def close(self):
        with self.lock:
            if not self.f.closed:
                self.f.flush()
                os.fsync(self.f.fileno())
                self.f.close()


@dataclass
class RxPacket:
    time_us: int
    channel: int
    data: bytes
    crc_ok: bool | None = None
    flags: dict[str, str] = field(default_factory=dict)

    @staticmethod
    def parse(line: str) -> RxPacket:
        # @rx <us> <ch> <hex> [crc=ok|bad] [rpd=0|1] [rssi=...]; no hex for an
        # empty payload
        parts = line.split()
        data = parts[3] if len(parts) > 3 and "=" not in parts[3] else ""
        flags = dict(p.split("=", 1) for p in parts[3:] if "=" in p)
        crc = flags.get("crc")
        return RxPacket(int(parts[1]), int(parts[2]), bytes.fromhex(data),
                        None if crc is None else crc == "ok", flags)


class Bench:
    """One bench device. Responses (@ok/@err) and events (@rx/@ev) are split by a reader thread."""

    def __init__(self, port: str, baudrate: int = 921600, echo_debug: bool = False, log: CaptureLog | None = None):
        self.log = log
        self.ser = serial.Serial(port, baudrate, timeout=0.1)
        self.name = port
        self.echo_debug = echo_debug
        self.responses: queue.Queue[str] = queue.Queue()
        self.events: queue.Queue[str] = queue.Queue()
        self._stop = False
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _read_loop(self):
        buf = b""
        while not self._stop:
            try:
                buf += self.ser.read(256)
            except serial.SerialException as e:
                if self.log:
                    self.log.write("#", f"serial error, capture ends: {e}")
                print(f"\n[{self.name}] serial port lost: {e}", file=sys.stderr)
                break
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.decode(errors="replace").strip()
                if self.log and line:
                    self.log.write("<", line)
                if line.startswith(("@ok", "@err")):
                    self.responses.put(line)
                elif line.startswith("@"):
                    self.events.put(line)
                elif line and self.echo_debug:
                    print(f"[{self.name}] {line}", file=sys.stderr)

    def close(self):
        self._stop = True
        self._reader.join(timeout=1)
        self.ser.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def cmd(self, line: str, timeout: float = 2.0) -> str:
        """Send one command, return the text after '@ok', raise BenchError on '@err'."""
        while not self.responses.empty():
            self.responses.get_nowait()
        if self.log:
            self.log.write(">", line)
        self.ser.write(line.encode() + b"\n")
        try:
            resp = self.responses.get(timeout=timeout)
        except queue.Empty:
            raise BenchError(f"{self.name}: no answer to '{line}'") from None
        if resp.startswith("@err"):
            raise BenchError(f"{self.name}: '{line}' -> {resp[5:]}")
        return resp[4:]

    def run_lines(self, lines, verbose: bool = True):
        for line in lines:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            resp = self.cmd(line)
            if verbose:
                print(f"> {line}" + (f"  -> {resp}" if resp else ""))

    def read_regs(self, reg: int, count: int = 1) -> bytes:
        return bytes.fromhex(self.cmd(f"r {reg:#x} {count}"))

    def write_regs(self, reg: int, data: bytes):
        self.cmd(f"w {reg:#x} {data.hex()}")

    def wait_event(self, prefix: str, timeout: float) -> str | None:
        end = time.monotonic() + timeout
        while (left := end - time.monotonic()) > 0:
            try:
                ev = self.events.get(timeout=left)
            except queue.Empty:
                return None
            if ev.startswith(prefix):
                return ev
        return None

    def packets(self, duration: float):
        """Yield the packets received during duration seconds."""
        end = time.monotonic() + duration
        while (left := end - time.monotonic()) > 0:
            try:
                ev = self.events.get(timeout=left)
            except queue.Empty:
                return
            if ev.startswith("@rx"):
                yield RxPacket.parse(ev)


def find_port(kind: str = "mpm") -> str:
    """Serial port of "mpm" (4-in-1 module), "cc" (CC2652 LaunchPad) or "v2" (MPM v2),
    any other value is a device."""
    if kind not in ("mpm", "cc", "v2"):
        return kind
    env = os.environ.get(f"{kind.upper()}_PORT")
    if env:
        # CC_PORT=v2: the MPM v2 is the CC2652 of the rig
        return find_port(env) if env != kind else env
    if kind == "mpm":
        ports = [p.device for p in list_ports.comports() if p.vid == MAPLE_VID]
    else:
        ids = XDS110 if kind == "cc" else CH343
        ports = sorted(p.device for p in list_ports.comports() if (p.vid, p.pid) == ids)
    if not ports:
        raise SystemExit(f"No {kind} serial port found, set ${kind.upper()}_PORT or use -p")
    return ports[0]


def setup_lines(path: str | None):
    if not path:
        return []
    with open(path) as f:
        return f.readlines()


def shell(bench: Bench):
    def printer():
        while True:
            ev = bench.events.get()
            print(f"\r{ev}\n> ", end="", flush=True)

    def marker(line: str) -> bool:
        """'! text' or 'mark text': an operator marker, written to the capture file, never sent to the dongle"""
        text = line[1:].strip() if line.startswith("!") else line[5:].strip() if line.lower().startswith("mark ") else None
        if text is None:
            return False
        if bench.log:
            bench.log.write("M", text)
            print(f"marker saved: {text}")
        else:
            print("marker not saved: no --log file (nothing sent to the dongle)")
        return True

    threading.Thread(target=printer, daemon=True).start()
    try:
        import readline  # noqa: F401  (line editing and history)
    except ImportError:
        pass
    while True:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not line:
            continue
        if marker(line):
            continue
        try:
            resp = bench.cmd(line)
            print(f"ok {resp}" if resp else "ok")
        except BenchError as e:
            print(f"error: {e}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-p", "--port", default="mpm", help="serial port, or mpm / cc / v2 (default: mpm)")
    ap.add_argument("-b", "--baud", type=int, default=921600,
                    help="baud rate, for UART devices like the mpm-v2 LaunchPad and MPM v2 (USB CDC ignores it)")
    ap.add_argument("-d", "--debug", action="store_true", help="show the module debug output")
    ap.add_argument("--log", metavar="FILE", help="save everything sent and received, with time stamps, to FILE "
                    "(never overwritten: a free name is chosen); '!' lines in the shell are markers")
    sub = ap.add_subparsers(dest="action", required=True)
    sub.add_parser("ports")
    sub.add_parser("shell")
    p = sub.add_parser("run")
    p.add_argument("file")
    p.add_argument("--listen", type=float, default=0, help="print events for N seconds after the file")
    p = sub.add_parser("exec")
    p.add_argument("commands", nargs="+")
    p.add_argument("--listen", type=float, default=0, help="print events for N seconds after the commands")
    args = ap.parse_args()

    if args.action == "ports":
        for port in list_ports.comports():
            vid = f"{port.vid:04x}:{port.pid:04x}" if port.vid is not None else "-"
            print(f"{port.device}\t{vid}\t{port.description}")
        return 0

    port = find_port(args.port)
    log = CaptureLog(args.log) if args.log else None
    if log:
        log.write("#", f"session start: mpm_bench_capture (mpm-v2 mpm_bench.py 2d370b0 + capture), port {port}, "
                       f"baud {args.baud}, action {args.action}")
        print(f"capturing to {log.path}", file=sys.stderr)
    try:
        bench = Bench(port, args.baud, echo_debug=args.debug, log=log)
    except serial.SerialException as e:
        if log:
            log.write("#", f"could not open {port}: {e}")
            log.close()
        raise SystemExit(f"error: {e}") from None
    try:
        return _run(args, bench)
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        if log:
            log.write("#", "interrupted (Ctrl+C)")
        return 130
    finally:
        if log:
            time.sleep(0.2)                       # let the reader thread write what is already in flight
            log.write("#", "session end")
            log.close()


def _run(args, bench):
    with bench:
        if args.action == "shell":
            shell(bench)
            return 0
        try:
            lines = setup_lines(args.file) if args.action == "run" else args.commands
            bench.run_lines(lines)
        except BenchError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        end = time.monotonic() + args.listen
        while (left := end - time.monotonic()) > 0:
            try:
                print(bench.events.get(timeout=left))
            except queue.Empty:
                break
    return 0


if __name__ == "__main__":
    sys.exit(main())
