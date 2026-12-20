#!/usr/bin/env python3
"""Checkpoint H1: checks the firmware files by size and SHA-256 before anything is flashed. Reads files only: it never
opens a serial port and never flashes.

  py tools\\h1_check_files.py --image <hdng-rx .bin> --restore <restore .bin>

Prints one line per file and a final OK or STOP. Exit 0 only if both files are exactly the expected ones."""
import argparse
import hashlib
import os
import sys

IMAGE = {"name": "hdng-rx 0.2.1-candidate (reproducible build, unsigned inspection image)", "bytes": 25960,
         "sha256": "05b46c39c6f53c90e83029bc1aa0d0ca57f8da751b3c22383433bf3877829a86"}
RESTORE = {
    "dac441a363f7fabd6a527593e2585deb875520a0d994fb96153e2dfe46bf9bb2": ("XN297Dump USB-debug 1.3.4.77 (mm-stm-xn297dump-usbdebug-v1.3.4.77.bin)", 59116),
    "b543dba4876fd94242b6e352382b05190e8aac538d8483d682d399a6b4441a19": ("HOPDIAG 3.4.1 USB (HOPDIAG341_USB.bin)", 93216),
    "c47958a66827f7354a88a8c58f958809302f42d0460d2cdb738d9bc67eafa14d": ("F35 V11 flight firmware (F35_V11_AETR.bin)", 117700),
}


def digest(p):
    d = open(p, "rb").read()
    return len(d), hashlib.sha256(d).hexdigest()


def main(argv):
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--image", required=True)
    a.add_argument("--restore", required=True)
    o = a.parse_args(argv)
    ok = True
    for label, p in (("image", o.image), ("restore", o.restore)):
        if not os.path.isfile(p):
            print("%-8s MISSING  %s" % (label, p))
            ok = False
            continue
        n, h = digest(p)
        if label == "image":
            good = n == IMAGE["bytes"] and h == IMAGE["sha256"]
            print("%-8s %s  %d bytes  %s  %s" % (label, "OK      " if good else "MISMATCH", n, h, IMAGE["name"] if good else
                                                  "expected %d bytes, %s" % (IMAGE["bytes"], IMAGE["sha256"])))
        else:
            known = RESTORE.get(h)
            good = bool(known) and known[1] == n
            print("%-8s %s  %d bytes  %s  %s" % (label, "OK      " if good else "UNKNOWN ", n, h, known[0] if good else
                                                  "not one of the three known restore images"))
        ok = ok and good
    print("OK: both files are the expected ones; continue with the next step." if ok else
          "STOP: do not flash. Report this output.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
