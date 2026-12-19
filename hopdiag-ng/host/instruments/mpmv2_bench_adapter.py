#!/usr/bin/env python3
"""HOPDIAG-NG adapter for Raphael Coeffic's mpm-v2 radio bench (ZBDongle-P, CC2652 LaunchPad, MPM v2).

Integration, not a re-implementation: the transport is mpm-v2's own `tools/bench/mpm_bench.py` (`Bench`), imported
from a pinned checkout ($MPMV2_DIR). The bench firmware is used unmodified. This adapter adds what HOPDIAG needs:

  - a transmit guard: only receive / survey / setup commands pass unless the run is declared active and authorised
    (fails closed: unknown commands are refused);
  - host receive timestamps (time.monotonic_ns) on every event, device time unwrapped (32-bit micros);
  - reset detection ("# mpm-v2 bench ready"): the settings are gone, the gap is recorded and the setup re-applied;
  - a version gate on `info` (sniffer=N) and the capability descriptor (caps/*.json) attached to the run record;
  - an append-only JSON-lines event log (one record per line, raw bench line kept verbatim).

No RF is produced by anything in this file unless `authorise_active()` was called by the operator's run.
"""
from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, field

PASSIVE_OK = {"info", "chip", "preset", "phy", "xn", "xaddr", "prefix", "nrf", "esb", "sync", "ch", "freq", "chplan",
              "trim", "autotrim", "rx", "rxraw", "rssiscan", "rssitrace", "stop", "syncthr", "cc2500", "a7105",
              "cyrf", "hs6200", "rf2500"}
ACTIVE_ONLY = {"tx", "txp", "txraw", "txrxraw", "timing", "fasst", "fasstest", "sfhss", "tfhss", "fhtx", "ack", "pwr",
               "seq"}
# everything else (peek, poke, ovr, hang, sched, unknown) is refused
MIN_SNIFFER = 13
RESET_MARK = "# mpm-v2 bench ready"


class GuardError(Exception):
    pass


def check_command(line: str, active: bool) -> str:
    """Returns the command word if allowed, raises GuardError otherwise."""
    words = line.split("#", 1)[0].split()
    if not words:
        raise GuardError("empty command")
    cmd = words[0].lower()
    if cmd == "chip" and (len(words) < 2 or words[1] not in ("cc2652", "cc2652p")):
        raise GuardError("chip: only the CC26xx radio (the SX1281 is not on the dongle)")
    if cmd in PASSIVE_OK:
        return cmd
    if cmd in ACTIVE_ONLY:
        if active:
            return cmd
        raise GuardError("'%s' transmits: refused outside an authorised active run" % cmd)
    raise GuardError("'%s' not on the reviewed command list" % cmd)


@dataclass
class Unwrapper:
    """32-bit microsecond counter -> monotonically increasing 64-bit (wrap every 71.6 min)."""
    bits: int = 32
    last: int | None = None
    epoch: int = 0

    def __call__(self, t: int) -> int:
        span = 1 << self.bits
        if self.last is not None and t < self.last and self.last - t > span // 2:
            self.epoch += span
        self.last = t
        return self.epoch + t

    def reset(self):
        self.last = None
        self.epoch = 0


@dataclass
class Event:
    host_ns: int
    kind: str                 # rx, raw, rssi, burst, end, ok, err, reset, gap, cmd, note
    line: str
    device_us: int | None = None
    fields: dict = field(default_factory=dict)

    def json(self) -> str:
        return json.dumps({"host_ns": self.host_ns, "kind": self.kind, "device_us": self.device_us,
                           "fields": self.fields, "line": self.line}, sort_keys=True)


def parse_line(line: str, unwrap: Unwrapper, host_ns: int) -> Event:
    """Bench line -> Event. Formats from docs/bench.md (line protocol)."""
    if line.startswith("!disconnect"):
        return Event(host_ns, "disconnect", line)
    if line.startswith(RESET_MARK):
        unwrap.reset()
        return Event(host_ns, "reset", line, None, {"reason": line.split("reset=")[-1] if "reset=" in line else ""})
    p = line.split()
    if not p:
        return Event(host_ns, "note", line)
    tag = p[0]
    if tag in ("@rx", "@raw") and len(p) >= 3:
        hexpart = p[3] if len(p) > 3 and "=" not in p[3] else ""
        f = dict(x.split("=", 1) for x in p[3:] if "=" in x)
        f.update({"ch": int(p[2]), "hex": hexpart})
        return Event(host_ns, tag[1:], line, unwrap(int(p[1])), f)
    if tag in ("@rssi", "@burst", "@end", "@ack", "@ev", "@trim"):
        return Event(host_ns, tag[1:], line, None, dict(x.split("=", 1) for x in p[1:] if "=" in x))
    if tag in ("@ok", "@err"):
        return Event(host_ns, tag[1:], line, None, dict(x.split("=", 1) for x in p[1:] if "=" in x))
    return Event(host_ns, "note", line)


class Mpmv2Bench:
    """One mpm-v2 bench instrument. `bench` is an mpm_bench.Bench (or a test double with the same interface)."""

    def __init__(self, bench, instrument_id: str, caps_path: str | None = None, log=None):
        self.b = bench
        self.id = instrument_id
        self.active = False
        self.unwrap = Unwrapper()
        self.setup: list[str] = []
        self.log = log
        self.caps = json.load(open(caps_path)) if caps_path else None
        self.info: dict = {}

    # --- run declaration
    def authorise_active(self, run_id: str, operator_ack: str):
        """Only called by an operator-approved active run. Recorded in the log."""
        if not operator_ack:
            raise GuardError("active run needs an operator acknowledgement string")
        self.active = True
        self._log(Event(time.monotonic_ns(), "note", "active run authorised", None, {"run": run_id, "ack": operator_ack}))

    def mark(self, text: str):
        """Operator/automatic marker: written to the event log and the raw transcript, never sent to the device
        (same record type 'M' as mpm_bench_capture.py)."""
        self._log(Event(time.monotonic_ns(), "marker", text, None, {"text": text}))
        tf = getattr(self.b, "transcript_file", None)
        if tf:
            from datetime import datetime, timezone
            tf.write("%s %d M %s\n" % (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), time.monotonic_ns(), text))
            tf.flush()

    def end_active(self):
        self.active = False

    def _log(self, ev: Event):
        if self.log:
            self.log.write(ev.json() + "\n")

    # --- commands
    def cmd(self, line: str, timeout: float = 2.0) -> str:
        check_command(line, self.active)
        self._log(Event(time.monotonic_ns(), "cmd", line))
        return self.b.cmd(line, timeout)

    def capabilities(self) -> dict:
        """Static descriptor (caps file) + what the device reports now (info) + a check that they agree."""
        info = self.info or self.identify()
        caps = dict(self.caps or {})
        caps["reported"] = info
        caps["device_matches_descriptor"] = (not self.caps) or info.get("dev") in ("cc2652p", "cc2652", "cc2652r1", "cc2755")
        return caps

    def identify(self) -> dict:
        resp = self.cmd("info")
        self.info = dict(x.split("=", 1) for x in resp.split() if "=" in x)
        sn = int(self.info.get("sniffer", "0"))
        if self.info.get("bench") != "1" or sn < MIN_SNIFFER:
            raise GuardError("not an mpm-v2 bench with sniffer>=%d: %r" % (MIN_SNIFFER, resp))
        return self.info

    def configure(self, lines: list[str]):
        """Setup kept for re-application after a watchdog reset."""
        for l in lines:
            check_command(l, False)          # setups are always passive
        self.setup = list(lines)
        for l in lines:
            self.cmd(l)

    def events(self, seconds: float):
        """Yields Events for `seconds`; a reset is reported, logged as a gap, and the setup re-applied."""
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            try:
                line = self.b.events.get(timeout=min(left, 0.2))
            except Exception:
                continue
            ev = parse_line(line, self.unwrap, time.monotonic_ns())
            self._log(ev)
            yield ev
            if ev.kind == "reset":
                gap = Event(time.monotonic_ns(), "gap", "instrument reset: observations missing until re-armed", None,
                            {"instrument": self.id})
                self._log(gap)
                yield gap
                for l in self.setup:
                    self.cmd(l)


# ---------------------------------------------------------------- passive configuration helpers (setup lines only)
def xn297_setup(address_hex: str, channel: int, crc=True, scramble=True, rate="1m", enhanced=False,
                max_len=32, fixed=False) -> list[str]:
    """XN297 reception (normal or enhanced). The bench's xn command: <crc> <scramble> <250k> [force_nrf] [enhanced]."""
    if rate not in ("1m", "250k"):
        raise ValueError("XN297 on the bench: 1m or 250k")
    return ["xn %d %d %d 0 %d" % (crc, scramble, rate == "250k", enhanced), "xaddr " + address_hex,
            "ch %d" % channel, "rx %d%s" % (max_len, " fixed" if fixed else "")]


def raw_setup(phy: str, sync_hex: str, channel: int | None = None, freq_khz: int | None = None,
              air_len: int = 64, cs_dbm: int | None = None) -> list[str]:
    """Raw demodulated capture after a chosen 1-4 byte sync word; phy: a preset name or 'phy <rate> <dev> <bw> ...'."""
    l = [phy if phy.startswith("phy ") else "preset " + phy, "sync " + sync_hex]
    l.append("freq %d" % freq_khz if freq_khz else "ch %d" % channel)
    l.append("rxraw %d%s" % (air_len, " %d" % cs_dbm if cs_dbm else ""))
    return l


def survey_setup(preset: str, first=0, last=83, ms=200, dbm=70) -> list[str]:
    return ["preset " + preset, "rssiscan %d %d %d %d" % (first, last, ms, dbm)]


@dataclass
class CaptureWindow:
    """What one capture could and could not have seen: reported with every result."""
    instrument: str
    setup: list
    prior_knowledge: dict
    t_start_ns: int = 0
    t_end_ns: int = 0
    counts: dict = field(default_factory=lambda: {"rx": 0, "crc_ok": 0, "crc_bad": 0, "raw": 0})
    resets: list = field(default_factory=list)
    disconnects: list = field(default_factory=list)
    stop_counters: dict = field(default_factory=dict)
    tx_seen: bool = False

    def validity(self) -> dict:
        tx = int(self.stop_counters.get("tx", "0") or 0)
        problems = []
        if self.resets:
            problems.append("instrument reset %d time(s): observations missing until re-armed" % len(self.resets))
        if self.disconnects:
            problems.append("serial disconnect: capture ends early")
        if tx:
            problems.append("instrument reports %d transmissions during a passive capture" % tx)
        if not self.stop_counters:
            problems.append("no stop counters: dropped-record count unknown")
        return {"valid": not problems, "problems": problems,
                "dropped_by_rf_core": self.stop_counters.get("buf_full"),
                "coverage": {"setup": self.setup,
                             "statement": "one channel and one address/sync word as configured; no conclusion about "
                                          "other channels, addresses or times outside the window"},
                "prior_knowledge": self.prior_knowledge,
                "duration_s": (self.t_end_ns - self.t_start_ns) / 1e9}


def capture(inst, setup: list, seconds: float, prior_knowledge: dict) -> tuple[CaptureWindow, list]:
    """Passive capture: configure, record for `seconds`, stop (counters), and report validity. Raw lines are in the
    instrument's transcript; Events are returned."""
    w = CaptureWindow(inst.id, list(setup), prior_knowledge)
    inst.configure(setup)
    w.t_start_ns = time.monotonic_ns()
    evs = []
    for ev in inst.events(seconds):
        evs.append(ev)
        if ev.kind == "rx":
            w.counts["rx"] += 1
            w.counts["crc_ok" if ev.fields.get("crc") == "ok" else "crc_bad"] += 1
        elif ev.kind == "raw":
            w.counts["raw"] += 1
        elif ev.kind == "reset":
            w.resets.append(ev.host_ns)
        elif ev.kind == "disconnect":
            w.disconnects.append(ev.host_ns)
            break
    w.t_end_ns = time.monotonic_ns()
    if not w.disconnects:
        resp = inst.cmd("stop")
        w.stop_counters = dict(x.split("=", 1) for x in resp.split() if "=" in x)
    return w, evs


VENDORED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "third_party", "mpmv2_cb6da60")


def mpmv2_dir():
    """the mpm-v2 host files: a checkout named by MPMV2_DIR if set (deliberate override), else the copy vendored in this
    repository (host/third_party/mpmv2_cb6da60: mpm_bench.py and pyserial, unmodified, pinned commit cb6da60)"""
    d = os.environ.get("MPMV2_DIR")
    if d and os.path.isfile(os.path.join(d, "tools", "bench", "mpm_bench.py")):
        return d
    return os.path.abspath(VENDORED)


def open_bench(port: str, transcript=None):
    """mpm_bench.Bench from the pinned mpm-v2 checkout ($MPMV2_DIR/tools/bench), unmodified, with one override:
    upstream's reader drops lines that do not start with '@' (debug output), which includes the watchdog's
    "# mpm-v2 bench ready reset=..." line. The subclass routes that one line to the event queue as well; everything
    else is upstream's behaviour. (Proposed upstream instead: let Bench report the reset line.)"""
    d = mpmv2_dir()
    for q in (os.path.join(d, "tools", "bench"), os.path.join(d, "lib", "pyserial")):
        if q not in sys.path:
            sys.path.insert(0, q)
    import serial                 # noqa: E402  (pyserial, as upstream)
    from mpm_bench import Bench   # noqa: E402  (upstream, unmodified)

    class ResetAwareBench(Bench):
        transcript_file = transcript

        def _t(self, direction, raw: bytes):
            if self.transcript_file:     # every byte line as received / sent, with host time: the raw evidence
                from datetime import datetime, timezone
                self.transcript_file.write("%s %d %s %s\n" % (
                    datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), time.monotonic_ns(), direction,
                    raw.decode(errors="backslashreplace").rstrip("\r")))
                self.transcript_file.flush()

        def cmd(self, line, timeout=2.0):
            self._t(">", line.encode())
            return super().cmd(line, timeout)

        def _read_loop(self):
            buf = b""
            while not self._stop:
                try:
                    buf += self.ser.read(256)
                except (serial.SerialException, OSError) as e:
                    self.events.put("!disconnect %s" % e)        # the port went away: capture invalid from here
                    self._t("#", ("serial error, capture ends: %s" % e).encode())
                    break
                while b"\n" in buf:
                    raw, buf = buf.split(b"\n", 1)
                    self._t("<", raw)
                    line = raw.decode(errors="replace").strip()
                    if line.startswith(("@ok", "@err")):
                        self.responses.put(line)
                    elif line.startswith("@") or line.startswith(RESET_MARK):
                        self.events.put(line)

    return ResetAwareBench(port)
