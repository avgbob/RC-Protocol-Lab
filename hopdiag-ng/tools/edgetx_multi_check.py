#!/usr/bin/env python3
"""Will EdgeTX's "Flash external Multi" accept this .bin? Reads files only (no port, no flashing).

  py tools\\edgetx_multi_check.py <file.bin> [<file.bin> ...]

The rule is EdgeTX's own (radio/src/io/multi_firmware_update.cpp/.h, EdgeTX main @ bb370ce, 18 Dec 2026):
  - the last 24 bytes are a MULTI signature: "multi-x<8 hex flags>-<8 digit version>" (V2) or "multi-stm..." (V1);
  - external module: (telemetry inversion OR STM32 board) AND bootloader support (0x80) AND CHECK_FOR_BOOTLOADER (0x100)
    AND MULTI_TELEMETRY (0x800).
A file without a signature is refused by the radio before anything is written. The flags describe capabilities the
firmware must really have: bootloader layout, reboot into the bootloader on the radio's STK500 sync (0x30 0x20 at
57600 baud), and MULTI telemetry frames to the radio. This tool only reads what the file claims."""
import hashlib
import sys

FLAGS = [(0x80, "bootloader support"), (0x100, "CHECK_FOR_BOOTLOADER"), (0x200, "INVERT_TELEMETRY"),
         (0x400, "MULTI_STATUS"), (0x800, "MULTI_TELEMETRY"), (0x1000, "DEBUG_SERIAL (USB)")]
BOARD = {0: "AVR", 1: "STM32", 2: "OrangeRX", 3: "?"}


def check(path):
    d = open(path, "rb").read()
    sig = d[-24:].decode("ascii", "replace")
    head = "%s  %d bytes  sha256 %s" % (path, len(d), hashlib.sha256(d).hexdigest())
    if sig.startswith("multi-x"):
        try:
            o = int(sig[7:15], 16)
        except ValueError:
            return head + "\n  REFUSED by EdgeTX: malformed signature %r" % sig, False
        ver = sig[16:24]
        have = [n for b, n in FLAGS if o & b]
        ext = ((o & 0x200) or (o & 3) == 1) and (o & 0x80) and (o & 0x100) and (o & 0x800)
        return (head + "\n  signature %s: board %s, version %s, channel order code %d, flags: %s\n  %s" % (
            sig, BOARD[o & 3], ".".join(str(int(ver[i:i + 2])) for i in range(0, 8, 2)), (o >> 2) & 0x1F,
            ", ".join(have) or "none",
            "ACCEPTED by EdgeTX for an external module" if ext else
            "REFUSED by EdgeTX for an external module: missing %s" % ", ".join(
                n for b, n in FLAGS if b in (0x80, 0x100, 0x800) and not o & b))), bool(ext)
    if sig.startswith("multi-stm") or sig.startswith("multi-avr") or sig.startswith("multi-orx"):
        ok = sig[10] == "b" and sig[11] == "c" and sig[12] == "s" and (sig[13] == "i" or sig.startswith("multi-stm"))
        return head + "\n  V1 signature %s: %s" % (sig, "ACCEPTED for an external module" if ok else "REFUSED for an external module"), ok
    return head + "\n  REFUSED by EdgeTX: no MULTI signature at the end of the file (last 24 bytes %r)" % sig, False


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    allok = True
    for p in argv:
        try:
            txt, ok = check(p)
        except OSError as e:
            txt, ok = "%s  MISSING (%s)" % (p, e), False
        print(txt)
        allok = allok and ok
    return 0 if allok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
