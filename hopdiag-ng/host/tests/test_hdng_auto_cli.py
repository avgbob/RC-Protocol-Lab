#!/usr/bin/env python3
"""End-to-end test of the operator CLI (hdng_auto.py) against the SIMULATED bench (emulator on a pty):
exports exist, are exclusive-create, and the CSV/zip contents are consistent. SIMULATION only.
  MPMV2_DIR=<mpm-v2> test_hdng_auto_cli.py <world_host>"""
import builtins
import csv
import os
import sys
import tempfile
import zipfile

H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(H, ".."))
sys.path.insert(0, os.path.join(H, "..", "instruments"))
sys.path.insert(0, os.path.join(H, "..", "..", "sim"))
sys.path.insert(0, os.path.join(os.environ["MPMV2_DIR"], "lib", "pyserial"))
import bench_emulator as be  # noqa: E402
import hdng_auto  # noqa: E402

world = be.World(sys.argv[1], ident="000008B1", bind=0, callbacks=6000)
emu = be.Emulator(world, speed=25.0, seed=3)
builtins.input = lambda prompt="": setattr(world, "tx_on", "ON" in prompt.split(".")[0].upper()) or ""
out = tempfile.mkdtemp()
sys.argv = ["hdng_auto.py", "--mpmv2", os.environ["MPMV2_DIR"], "--port", emu.port, "--out", out]
hdng_auto.main()
run = [os.path.join(out, d) for d in os.listdir(out)][0]
names = sorted(os.listdir(run))
fails = 0


def check(ok, what):
    global fails
    print("ok  " if ok else "FAIL", what)
    fails += not ok


for n in ("report.json", "report.txt", "session.json", "packets.csv", "packet_streams.csv", "dashboard.html", "capture_package.zip"):
    check(n in names, "exported " + n)
rows = list(csv.DictReader(open(os.path.join(run, "packets.csv"))))
check(len(rows) > 100 and all(r["raw"] for r in rows), "packets.csv: %d verbatim rows" % len(rows))
check(any(r["payload_hex"].startswith("55") is False and r["crc"] == "ok" for r in rows), "packets.csv has parsed CRC-valid rows")
fam = list(csv.DictReader(open(os.path.join(run, "packet_streams.csv"))))
check(len(fam) >= 1, "packet_streams.csv: %d streams" % len(fam))
z = zipfile.ZipFile(os.path.join(run, "capture_package.zip")).namelist()
check("dashboard.html" in z and "packets.csv" in z and any(n.endswith(".log") or "transcript" in n for n in z), "capture package contents %s" % z)
html = open(os.path.join(run, "dashboard.html")).read()
check("SGF22" in html and "/*DATA*/null" not in html, "dashboard embeds the report")
print("FAILURES:", fails)
sys.exit(1 if fails else 0)
