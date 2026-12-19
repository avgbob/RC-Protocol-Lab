#!/usr/bin/env python3
"""Builds the local test package of the toy aircraft recorder (XN297Dump listen-only pathway).

  python3 tools/make_contrib_test_package.py [OUT_DIR]

Contents: the built page, a fallback launcher that serves it on 127.0.0.1, the Python re-checker (drag a saved zip onto
Check-Contribution.cmd), the test plan, licences. No firmware is included; nothing in the package writes to a serial
port."""
import hashlib
import os
import subprocess
import sys
import zipfile

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(H, "tools"))
import build_contrib_page as B  # noqa: E402
import json  # noqa: E402

SPEC = json.load(open(os.path.join(H, "host", "hdcoll", "capture_check_spec.json"), encoding="utf-8"))
NAME = "HOPDIAG-NG-Toy-Aircraft-Recorder-%s-test" % SPEC["version"]

SERVE = '''"""Serves the recorder page on this computer only (127.0.0.1) and opens it, for browsers that refuse USB serial on a
page opened from a file. Nothing else is served; close this window to stop."""
import functools, http.server, os, socketserver, webbrowser
here = os.path.dirname(os.path.abspath(__file__))
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=here)
with socketserver.TCPServer(("127.0.0.1", 0), H) as s:
    url = "http://127.0.0.1:%d/Toy-Aircraft-Recorder.html" % s.server_address[1]
    print("Recorder page: " + url + "\\nClose this window when you are done.")
    webbrowser.open(url)
    s.serve_forever()
'''
START = '''@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (python serve_recorder.py) else (py -3 serve_recorder.py)
pause
'''
CHECK = '''@echo off
cd /d "%~dp0"
if "%~1"=="" (
  echo Drag the .zip file the recorder page saved onto Check-Contribution.cmd.
  pause
  exit /b
)
where py >nul 2>nul
if errorlevel 1 (python checker\\tools\\check_contribution.py "%~1") else (py -3 checker\\tools\\check_contribution.py "%~1")
pause
'''
README = '''HOPDIAG-NG toy aircraft recorder, local test package (capture check spec {ver})
=============================================================================

What this is
  Raphael Coeffic's sniffer_web recording page with one addition: a listen-only path for a MULTI-Module that runs the
  XN297Dump DEBUG firmware, and an automatic check of every recording as it ends. Receive only: the page opens the
  module's USB port and never writes to it (tested: zero bytes written). It installs no firmware.

Before you start
  * Propellers off or motors unplugged, aircraft on the table, for the whole session.
  * The IRX4 must already run your XN297Dump debug build (the one you used for the October F35 logs). This package
    does not flash anything.
  * Close anything else that uses the module's COM port (PuTTY, the HOPDIAG app).
  * On the Q X7, make or pick a model with MULTI protocol XN297Dump, sub-protocol AUTO. (Your enhanced fixed-channel
    build also works; the page then says the channel order can't be seen with that mode, which is expected.)

Test with your F35
  1. Double-click Toy-Aircraft-Recorder.html. It opens in your browser; use Chrome or Edge.
     If the page says the browser can't talk to USB serial ports, double-click Start-Recorder.cmd instead
     (it serves the same page on 127.0.0.1 with Python 3; nothing else is served).
  2. Connect the USB port on the IRX4 module to the PC, switch the Q X7 on with the XN297Dump model, and press
     "Choose the radio's MULTI module". Pick the module (USB 1EAF:0004). The status line should become
     "The module is sending XN297Dump output" once the stock F35 transmitter is on.
  3. Fill in Aircraft (for example "SAYZON F35") and Radio.
  4. Do steps 1 to 6 in order with the stock F35 transmitter and the aircraft, as each step says. Read the line under
     each step when it ends: a tick means keep going; a cross comes with one sentence saying what to do; press
     "Record again". Rudder, switches and "transmitter off" are optional.
     Worth trying on purpose once: record the throttle step without moving anything, and check the page asks you to
     record it again.
  5. When the save box says "All required steps are done", press "Save the file".
  6. Drag the saved .zip onto Check-Contribution.cmd. It checks every recording again with the Python implementation
     and must say "page and Python agree: True". Send me that output and, if you like, the zip.

What I would like to hear back
  * whether the module was recognised without help, and anything that needed explaining;
  * every message the page showed under a step (screenshots are fine);
  * the Check-Contribution output.

Files
  Toy-Aircraft-Recorder.html   the page (sha256 {sha})
  Start-Recorder.cmd           fallback launcher (serves the page on 127.0.0.1 only)
  Check-Contribution.cmd       re-check a saved zip with the Python implementation
  checker\\                     the Python capture check (spec {ver}) and the importer it uses
  LICENSE-NOTES.txt            licences and attribution
'''
NOTES = '''The recorder page is a modified version of tools/sniffer_web/index.html from Raphael Coeffic's mpm-v2 repository
(commit 374a1d4efae60e333aa310cce7857b6d252c5fe8), licensed GPL-3.0. The modification (XN297Dump listen-only path, the
XN297 toy aircraft steps, the capture check) is part of HOPDIAG-NG (avgbob/RC-Protocol-Lab), GPL-3.0-or-later. The
unmodified upstream page and the build script are in the repository: hopdiag-ng/contrib/sniffer_web/upstream/index.html
and hopdiag-ng/tools/build_contrib_page.py. The full GPL-3.0 text: https://www.gnu.org/licenses/gpl-3.0.txt
'''


def crlf(t):
    return t.replace("\r\n", "\n").replace("\n", "\r\n")


def build(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    page = B.build()
    sha = hashlib.sha256(page.encode("utf-8")).hexdigest()
    zp = os.path.join(out_dir, NAME + ".zip")
    n = 1
    while os.path.exists(zp):                       # never overwrite an earlier package
        n += 1
        zp = os.path.join(out_dir, "%s (%d).zip" % (NAME, n))
    files = {
        "Toy-Aircraft-Recorder.html": page,
        "Start-Recorder.cmd": crlf(START),
        "serve_recorder.py": SERVE,
        "Check-Contribution.cmd": crlf(CHECK),
        "README-FIRST.txt": crlf(README.format(ver=SPEC["version"], sha=sha)),
        "LICENSE-NOTES.txt": crlf(NOTES),
    }
    for rel in ("tools/check_contribution.py", "host/hdcoll/capture_check.py", "host/hdcoll/capture_check_spec.json",
                "host/imports/formats.py"):
        files["checker/" + rel] = open(os.path.join(H, rel), encoding="utf-8").read()
    with zipfile.ZipFile(zp, "x", zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr("%s/%s" % (NAME, k), v)
    return zp, sha


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(H, "build", "contrib_package")
    zp, sha = build(out)
    a = subprocess.run([sys.executable, os.path.join(H, "tools", "privacy_audit.py"), zp], capture_output=True, text=True)
    print(zp, "page sha256", sha[:16], "|", a.stdout.strip().splitlines()[-1])
    sys.exit(a.returncode)
