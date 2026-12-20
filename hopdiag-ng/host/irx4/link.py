"""Line link to the IRX4 receive-only capture firmware (firmware/irx4_rx), with the RECEIVE-ONLY COMMAND ALLOWLIST.

Nothing reaches the module unless it matches ALLOWED exactly (verb and argument grammar). The firmware has no
transmit verb either; the allowlist is the host-side half of the same rule and fails closed: a new or unknown
command is refused here, before the transport sees it.

Before any acquisition `Link.verify()` must succeed: the device has to identify itself as the receive-only firmware
(`hdng-rx=1 tx=never`) with a transmit-guard counter of zero. Any other device (a normal MULTI-Module firmware, a
different instrument, a silent port) is refused.

Transcript lines use the format of the existing capture logs (`<utc> <monotonic> <dir> <text>`, dir: > sent,
< received, M marker), so host/passive/corpus.py reads them unchanged."""
from __future__ import annotations

import datetime
import os
import sys
import re
import time

ALLOWED = {
    "info": r"info",
    "stop": r"stop",
    "chip": r"chip (nrf24|cc2500|a7105|cyrf6936)",
    "preset": r"preset (nrf250k|nrf1m|nrf2m)",
    "phy": r"phy \d{3,7}( \d{1,7}){0,2}",
    "ch": r"ch \d{1,3}",
    "chplan": r"chplan 2400000000 1000000",
    "sync": r"sync (none|[0-9a-f]{4,10})",
    "rxraw": r"rxraw \d{1,2} \d{1,3}",
    "rssiscan": r"rssiscan \d{1,3} \d{1,3} \d{1,4} \d{1,3}",
    "rssitrace": r"rssitrace \d{1,5} \d{1,3}( \d{1,5})?",
}


class CommandRejected(Exception):
    """the host refused to send a line (not on the receive-only allowlist)"""


class Refused(Exception):
    """the device answered @err"""


class NoResponse(Exception):
    """no answer within the timeout"""


class NotReceiveOnly(Exception):
    """the device did not identify itself as the receive-only firmware"""


def check_command(line):
    w = line.split(" ", 1)[0]
    pat = ALLOWED.get(w)
    if pat is None or not re.fullmatch(pat, line):
        raise CommandRejected("not a receive-only command: %r" % line)
    return line


def _utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class Link:
    def __init__(self, transport, transcript=None):
        self.t = transport
        self.tf = transcript          # open text file or None
        self.pending = []             # event lines received while waiting for a reply
        self.device_us = None         # device/virtual clock (simulations report it with '#tick')
        self.identity = None
        self.sent = []

    # ------------------------------------------------------------------ transcript
    def _log(self, d, text):
        if self.tf:
            self.tf.write("%s %.6f %s %s\n" % (_utc(), time.monotonic(), d, text))
            self.tf.flush()

    def marker(self, text):
        self._log("M", text)

    # ------------------------------------------------------------------ I/O
    def _read(self, timeout):
        line = self.t.readline(timeout)
        if line is None:
            return None
        line = line.strip()
        if line.startswith("#tick"):
            try:
                self.device_us = int(line.split()[1])
            except (IndexError, ValueError):
                pass
            return ""
        if line:
            self._log("<", line)
        return line

    def cmd(self, line, timeout=3.0):
        check_command(line)
        self.t.write((line + "\n").encode("ascii"))
        self.sent.append(line)
        self._log(">", line)
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            r = self._read(min(0.2, max(0.01, end - time.monotonic())))
            if r is None or r == "":
                continue
            if r.startswith("@ok"):
                return r
            if r.startswith("@err"):
                raise Refused(r)
            if r.startswith("@"):
                self.pending.append(r)
        raise NoResponse("no reply to %r" % line)

    def events(self, seconds, until_end=False, idle_timeout=5.0, stop_when=None):
        """yield event lines for `seconds` (device time for simulated transports, wall time for the module).
        until_end: the command ends itself with @end (rssiscan, rssitrace); `seconds` is then its expected duration.
        On the module (wall clock) the lines arrive after the command reply, so the wait runs until @end, bounded by
        twice the expected duration plus 5 s, and by idle_timeout without any line; a missing @end raises NoResponse
        instead of returning an empty, 'completed' result (SIM-01)."""
        virtual = getattr(self.t, "virtual", False)
        if virtual:
            wall_end = time.monotonic() + max(60.0, seconds * 4)
        elif until_end:
            wall_end = time.monotonic() + 2 * seconds + 5.0
        else:
            wall_end = time.monotonic() + seconds
        dev_end = None                 # set from the first clock report seen during this capture
        last = time.monotonic()
        while self.pending:
            l = self.pending.pop(0)
            yield l
            if l.startswith("@end"):
                return
        while time.monotonic() < wall_end:
            if stop_when is not None and not virtual and stop_when():
                return                     # ended early by the host (an operator answer), not by the device
            r = self._read(0.05)
            if virtual and not until_end and self.device_us is not None:
                if dev_end is None:
                    dev_end = self.device_us + int(seconds * 1e6)
                elif self.device_us >= dev_end:
                    if r and r.startswith("@"):
                        yield r
                    return
            if r is None or r == "":
                if (virtual or until_end) and time.monotonic() - last > idle_timeout:
                    raise NoResponse("device stopped answering" if virtual else
                                     "no line for %.0f s before the end of the command" % idle_timeout)
                continue
            last = time.monotonic()
            if r.startswith("@"):
                yield r
                if r.startswith("@end"):
                    return
        if until_end and not virtual:
            raise NoResponse("the command did not end (@end) within %.0f s" % (2 * seconds + 5.0))

    def drain(self, seconds=0.05):
        end = time.monotonic() + seconds
        self.pending = []
        while time.monotonic() < end:
            self._read(0.01)

    # ------------------------------------------------------------------ receive-only identity
    def verify(self):
        try:
            self.cmd("stop")
        except Refused:
            pass
        r = self.cmd("info")
        kv = dict(x.split("=", 1) for x in r.split()[1:] if "=" in x)
        if kv.get("hdng-rx") != "1" or kv.get("tx") != "never":
            raise NotReceiveOnly("the device on this port is not the HOPDIAG-NG receive-only firmware: %r" % r)
        if kv.get("guard", "0") != "0":
            raise NotReceiveOnly("the firmware's transmit guard has tripped (guard=%s): stop and report this" % kv["guard"])
        kv["chips"] = dict((c.split(":")[0], c.split(":")[1] == "1") for c in kv.get("chips", "").split(",") if ":" in c)
        self.identity = kv
        return kv

    def close(self):
        try:
            self.cmd("stop")
        except Exception:
            pass
        self.t.close()


class SerialTransport:
    """the module's native USB serial port (pyserial)"""
    virtual = False

    def __init__(self, port):
        try:
            try:
                import serial  # noqa: PLC0415
            except ImportError:      # the copy vendored with the MPM-v2 bench files (pyserial 3.5, BSD-3-Clause)
                sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "third_party", "mpmv2_cb6da60", "lib", "pyserial"))
                import serial  # noqa: PLC0415
        except ImportError as e:
            raise RuntimeError("pyserial is not installed: run  py -m pip install pyserial") from e
        self.s = serial.Serial(port, 115200, timeout=0.05, write_timeout=2)
        self.buf = b""

    def write(self, b):
        self.s.write(b)

    def readline(self, timeout):
        end = time.monotonic() + timeout
        while True:
            i = self.buf.find(b"\n")
            if i >= 0:
                line, self.buf = self.buf[:i], self.buf[i + 1:]
                return line.decode("ascii", "replace")
            if time.monotonic() >= end:
                return None
            self.buf += self.s.read(4096)

    def read_chunk(self, timeout):
        """raw bytes for the continuous reader (capture_ng/reader.py): whatever arrived within about `timeout`
        (b'' when nothing did). A vanished port raises (pyserial SerialException is an OSError) so the reader can
        record the disconnect and reconnect. Bytes already buffered by readline() are returned first."""
        if self.buf:
            b, self.buf = self.buf, b""
            return b
        self.s.timeout = max(0.0, timeout)
        return self.s.read(max(1, self.s.in_waiting or 1)) + (self.s.read(self.s.in_waiting) if self.s.in_waiting else b"")

    def close(self):
        self.s.close()


class ProcTransport:
    """the firmware core compiled for the host (firmware/irx4_rx/sim/hdrx_sim) over pipes: tests on Linux"""
    virtual = True

    def __init__(self, exe, air_file, speed=40):
        import os  # noqa: PLC0415
        import queue  # noqa: PLC0415
        import subprocess  # noqa: PLC0415
        import threading  # noqa: PLC0415
        env = dict(os.environ, HDRX_SIM_SPEED=str(speed))
        self.p = subprocess.Popen([exe, air_file], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env=env)
        self.q = queue.Queue()
        threading.Thread(target=lambda: [self.q.put(l) for l in self.p.stdout], daemon=True).start()

    def write(self, b):
        self.p.stdin.write(b)
        self.p.stdin.flush()

    def readline(self, timeout):
        import queue  # noqa: PLC0415
        try:
            return self.q.get(timeout=timeout).decode("ascii", "replace")
        except queue.Empty:
            return None

    def close(self):
        try:
            self.p.stdin.close()
        except Exception:
            pass
        self.p.wait(timeout=10)
        self.returncode = self.p.returncode
        self.stderr = self.p.stderr.read().decode("ascii", "replace")


def list_ports():
    """candidate serial ports, most likely first (the Maple/STM32 USB serial IDs used by the module's native port)"""
    try:
        from serial.tools import list_ports as lp  # noqa: PLC0415
    except ImportError:
        return []
    out = []
    for p in lp.comports():
        likely = (p.vid, p.pid) in ((0x1EAF, 0x0004), (0x1EAF, 0x0024), (0x0483, 0x5740))
        out.append({"port": p.device, "description": p.description or "", "likely": likely,
                    "vid_pid": "%04x:%04x" % (p.vid, p.pid) if p.vid else ""})
    return sorted(out, key=lambda x: (not x["likely"], x["port"]))
