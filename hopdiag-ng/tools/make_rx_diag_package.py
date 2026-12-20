#!/usr/bin/env python3
"""Builds the small Windows package of the receive-only reception diagnostic (tools/rx_diag.py) with the host modules
it needs (the IRX4 receive-only link, the XN297 frame check, the engine's frame-class rule) and pyserial. No firmware,
no application, nothing that transmits.   python3 tools/make_rx_diag_package.py OUT_DIR"""
import hashlib
import os
import subprocess
import sys
import zipfile

R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
KEEP = ("tools/rx_diag.py", "host/irx4/", "host/xn297probe/", "host/passive/", "host/blindrf/", "host/encoding/",
        "host/hypotheses/", "host/instruments/", "host/third_party/hopdiag_fingerprints/", "host/third_party/hopdiag_fingerprints_db/",
        "host/third_party/mpmv2_cb6da60/lib/pyserial/")
DROP = ("host/instruments/mpmv2_bench_adapter.py",)
CMD = r'''@echo off
rem Receive-only reception diagnostic (IRX4 Plus with hdng-rx 0.3.1), an F35 troubleshooting tool.
rem Usage: Run-RX-Diagnostic.cmd COM4 [--channels N N ...] [--seconds S]
rem   --channels: channels to compare in addition to the ones the tool's own inventory finds (optional)
cd /d "%~dp0"
if "%~1"=="" (echo Give the module's port, for example: Run-RX-Diagnostic.cmd COM4 --channels 12 27 42 57 & pause & exit /b)
where py >nul 2>nul
if errorlevel 1 (python tools\rx_diag.py %*) else (py -3 tools\rx_diag.py %*)
pause
'''
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
files = [f for f in subprocess.run(["git", "ls-files"], cwd=R, capture_output=True, text=True, check=True).stdout.split("\n")
         if f.startswith(KEEP) and not f.startswith(DROP) and "/tests/" not in f]
name = "HDNG-RX-Diagnostic-0.3.1"
zp = os.path.join(out, name + ".zip")
sums = []
with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
    for f, data in [(f, open(os.path.join(R, f), "rb").read()) for f in sorted(files)] + [("Run-RX-Diagnostic.cmd", CMD.replace("\n", "\r\n").encode())]:
        zi = zipfile.ZipInfo("%s/%s" % (name, f), date_time=(2026, 12, 20, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(zi, data)
        sums.append("%s  %s" % (hashlib.sha256(data).hexdigest(), f))
    z.writestr("%s/SHA256SUMS.txt" % name, "\n".join(sums) + "\n")
h = hashlib.sha256(open(zp, "rb").read()).hexdigest()
open(zp + ".sha256", "w").write("%s  %s.zip\n" % (h, name))
print("%s  %s.zip (%d files)" % (h, name, len(files) + 1))
