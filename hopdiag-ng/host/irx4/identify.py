"""Firmware identification and device states.

Three states are kept apart, and only the third lets a capture session start on the IRX4:

  UNIDENTIFIED          nothing reliable is known about the firmware behind the port (USB IDs say which USB chip or
                        bootloader is present, never which firmware runs).
  TRANSMIT-CAPABLE      identified firmware that can transmit: MultiProtocol, HOPDIAG 3.x (the F35 transmit
                        diagnostic), or the MPM-v2 bench firmware (whose transmit commands HOPDIAG-NG's adapter refuses).
  RECEIVE-ONLY          the hdng-rx firmware answered `info` with hdng-rx=1, tx=never, guard=0.

Identification is done in two separately approved steps:
  1. LISTEN: open the port (115200, DTR/RTS as the proven tools leave them), send nothing, read for a while. HOPDIAG 3.x
     prints checksummed records (an `H` record with its version every 30 s); the MPM-v2 bench prints its ready line
     after a reset; MultiProtocol release builds print nothing.
  2. PROBE (only if LISTEN saw nothing that identifies the firmware): send `info` once. hdng-rx answers with its
     identity; HOPDIAG 3.x answers an unchecksummed line with an error acknowledgement and does nothing; MultiProtocol
     ignores USB input. `info` is not the STM32duino bootloader reset sequence (baud 1200, or DTR falling then "1EAF").

Port-open side effects (board core multi4in1 STM32F1 1.3.1, cores/maple/usb_serial.cpp lines 248-330): the module
resets into its USB bootloader only when the host sets 1200 baud after a DTR falling edge, or sends "1EAF" right after
a DTR falling edge. Opening at 115200 and never sending "1EAF" does neither. The Sonoff ZBDongle-P differs: its CP2102N
RTS drives the CC2652P reset and DTR its BOOT pin (mpm-v2 docs/bench.md), so opening may restart the bench firmware;
the bench tool used on the operator's hardware opens it the same way, and the adapter recognises the ready line.
"""
from __future__ import annotations

import re
import time

UNIDENTIFIED = "UNIDENTIFIED"
TRANSMIT_CAPABLE = "TRANSMIT-CAPABLE"
RECEIVE_ONLY = "RECEIVE-ONLY"

R_HOPDIAG_REC = re.compile(r"^([A-Z]),(\d+),(.*)\*([0-9A-Fa-f]{2})$")
R_HOPDIAG_ACK = re.compile(r"^Z,\d+,\d+,(OK|ERR),")
R_HOPDIAG_VER = re.compile(r"hopdiag [0-9][0-9.]*[-\w]*")
R_HDRX = re.compile(r"(^|\s)hdng-rx=1(\s|$)")


def _xor_ok(line):
    m = R_HOPDIAG_REC.match(line)
    if not m:
        return False
    body = line[:line.rindex("*")]
    x = 0
    for ch in body:
        x ^= ord(ch)
    return x == int(m.group(4), 16)


def classify(lines, probed=False):
    """lines received from the device (and, if probed, its answer to `info`) -> identification dict"""
    lines = [l.strip() for l in lines if l and l.strip()]
    hop = [l for l in lines if _xor_ok(l) or R_HOPDIAG_ACK.match(l)]
    if hop:
        ver = next((m.group(0) for l in hop for m in [R_HOPDIAG_VER.search(l)] if m), None)
        return {"state": TRANSMIT_CAPABLE, "firmware": "HOPDIAG %s" % (ver or "3.x (version line not yet seen)"),
                "evidence": hop[:3], "basis": "checksummed HOPDIAG records (LOG_FORMAT.md)",
                "receive_only": False, "note": "the F35 transmit diagnostic: transmits whenever the radio drives it"}
    hd = [l for l in lines if l.startswith("@ok") and R_HDRX.search(l)]
    if hd:
        kv = dict(x.split("=", 1) for x in hd[-1][3:].split() if "=" in x)
        if kv.get("sim") or kv.get("fw") in (None, "none"):
            return {"state": UNIDENTIFIED, "firmware": "a simulator or a firmware without version", "evidence": hd[-1:],
                    "basis": "info reply", "receive_only": False, "note": "not accepted as a module"}
        ok = kv.get("tx") == "never" and kv.get("guard") == "0"
        return {"state": RECEIVE_ONLY if ok else TRANSMIT_CAPABLE, "firmware": "hdng-rx %s" % kv.get("fw"),
                "evidence": hd[-1:], "basis": "info reply: hdng-rx=1 tx=%s guard=%s" % (kv.get("tx"), kv.get("guard")),
                "receive_only": ok, "note": "" if ok else "hdng-rx reported a transmit or guard problem: not accepted"}
    ready = [l for l in lines if l.startswith("# hdng-rx ready")]
    if ready:
        return {"state": UNIDENTIFIED, "firmware": "hdng-rx (boot line only)", "evidence": ready[-1:],
                "basis": "boot line; receive-only is accepted only from the info reply", "receive_only": False,
                "note": "probe with info to confirm"}
    bench = [l for l in lines if l.startswith("# mpm-v2 bench ready") or (l.startswith("@ok") and "bench=1" in l)]
    if bench:
        return {"state": TRANSMIT_CAPABLE, "firmware": "MPM-v2 bench", "evidence": bench[-1:],
                "basis": "bench ready line / info reply", "receive_only": False,
                "note": "the bench firmware can transmit; HOPDIAG-NG's adapter sends it receive commands only"}
    # MultiProtocol DEBUG build (native-USB debug option): it prints its protocol selection, and the XN297Dump protocol
    # prints what it receives. The firmware can transmit (any other protocol selected on the radio does), so it is
    # TRANSMIT-CAPABLE; pathway A only records what it prints and never sends it anything.
    dump = [l for l in lines if l.startswith("XN297 dump,") or l.startswith("RX on channel:") or re.match(r"^RX:\s*\d+us C=\d+", l)]
    multi = [l for l in lines if l.startswith("Protocol selected:") or l.startswith("Proto=")]
    if dump or multi:
        return {"state": TRANSMIT_CAPABLE, "firmware": "MultiProtocol debug build" + (" (XN297Dump output)" if dump else ""),
                "evidence": (dump or multi)[:3], "basis": "MultiProtocol debug prints", "receive_only": False,
                "passive_recording": bool(dump),
                "note": "listen only: HOPDIAG-NG records what this module prints and sends it nothing" if dump else
                        "the module runs another protocol: on the radio, select protocol XN297Dump, sub-protocol AUTO"}
    return {"state": UNIDENTIFIED, "firmware": "unknown", "evidence": lines[:3],
            "basis": "nothing identifying %s" % ("after the info probe" if probed else "while listening"),
            "receive_only": False, "note": "MultiProtocol release builds print nothing on USB" if not lines else ""}


def listen(port, seconds=35.0, baud=115200, open_port=None):
    """open, send NOTHING, read for `seconds`; returns (lines, identification). Needs the operator's approval."""
    if open_port is None:
        import serial  # noqa: PLC0415
        s = serial.Serial(port, baud, timeout=0.2)
    else:
        s = open_port(port)
    lines, buf, t_end = [], b"", time.monotonic() + seconds
    try:
        while time.monotonic() < t_end:
            b = s.read(256)
            if b:
                buf += b
                while b"\n" in buf:
                    l, buf = buf.split(b"\n", 1)
                    lines.append(l.decode("ascii", "replace").rstrip("\r"))
                ident = classify(lines)
                if ident["state"] == TRANSMIT_CAPABLE:     # nothing more to learn; stop listening early
                    return lines, ident
    finally:
        s.close()
    return lines, classify(lines)


def probe(port, baud=115200, open_port=None, wait=1.5):
    """send `info` once and read the answer (only after LISTEN found nothing identifying, and with approval)"""
    if open_port is None:
        import serial  # noqa: PLC0415
        s = serial.Serial(port, baud, timeout=0.2)
    else:
        s = open_port(port)
    lines, buf = [], b""
    try:
        s.write(b"info\n")
        t_end = time.monotonic() + wait
        while time.monotonic() < t_end:
            b = s.read(256)
            if b:
                buf += b
                while b"\n" in buf:
                    l, buf = buf.split(b"\n", 1)
                    lines.append(l.decode("ascii", "replace").rstrip("\r"))
    finally:
        s.close()
    return lines, classify(lines, probed=True)
