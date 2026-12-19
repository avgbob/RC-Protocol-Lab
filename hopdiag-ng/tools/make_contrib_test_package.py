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
FW = {"name": "mm-stm-xn297dump-usbdebug-v1.3.4.77.bin", "bytes": 59116,
      "sha256": "dac441a363f7fabd6a527593e2585deb875520a0d994fb96153e2dfe46bf9bb2",
      "body_sha256": "8af52eca9a292da06e52c325b852d208585de59be100fc8a5873e7c8b2bbce5a",
      "source": "avgbob/DIY-Multiprotocol-TX-Module branch xn297dump-auto-fixes, commit 0a44b6ff98868c017fbf0b0df0f4a7a47d634e8c",
      "build": "GitHub Actions run 50358761601, artifact 17253499512 (multi-test-build)", "version": "1.3.4.77"}
CHECK_FW_PY = '''"""Checks that a firmware file is the expected XN297Dump USB-debug build for this recorder. Reads the file only:
it never opens a serial port and never flashes anything."""
import hashlib, os, sys
EXPECT = %r
p = sys.argv[1] if len(sys.argv) > 1 else ""
if not os.path.isfile(p):
    print("Drag the firmware .bin file onto Check-Firmware-File.cmd."); sys.exit(2)
d = open(p, "rb").read()
h = hashlib.sha256(d).hexdigest()
print("file:   %%s\\nbytes:  %%d\\nsha256: %%s" %% (os.path.basename(p), len(d), h))
if h == EXPECT["sha256"] and len(d) == EXPECT["bytes"]:
    print("OK: this file is the expected build %%s (MULTI %%s, XN297Dump with USB debug output)." %% (EXPECT["name"], EXPECT["version"]))
    print("This checks the file only, not what is installed on a module.")
    sys.exit(0)
print("NOT the expected build. Expected %%s, %%d bytes, sha256 %%s." %% (EXPECT["name"], EXPECT["bytes"], EXPECT["sha256"]))
sys.exit(1)
''' % FW
CHECK_FW_CMD = '''@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (python check_firmware_file.py "%~1") else (py -3 check_firmware_file.py "%~1")
pause
'''
README = '''HOPDIAG-NG toy aircraft recorder, local test package (capture check spec {ver})
=============================================================================

What this is
  Raphael Coeffic's sniffer_web recording page with one addition: a listen-only path for a MULTI-Module that runs the
  XN297Dump DEBUG firmware, and an automatic check of every recording as it ends. Receive only: the page opens the
  module's USB port and never writes to it (tested: zero bytes written). It installs no firmware.

Expected firmware for this recorder (the page does not install firmware)
  File:     {fw_name}   ({fw_bytes} bytes)
  SHA-256:  {fw_sha}
  Source:   {fw_source}
  Built by: {fw_build}
  It is MULTI {fw_version}: MultiProtocol firmware with the XN297Dump protocol and its output on the module's
  native USB port (USB debug build).
  Compatible with: STM32F103CB MULTI-Modules with the USB bootloader (application at 0x08002000), such as the
  iRangeX IRX4 Plus. Channel order AETR. Check the file before loading it: drag it onto Check-Firmware-File.cmd.

  Important: this is ordinary MultiProtocol firmware, so it CAN transmit. It only listens while the radio's model uses
  the XN297Dump protocol. Select the XN297Dump model before you start recording, and stay on it until you are done.
  The recorder never sends anything to the module.

  Loading it is your own explicit step, done the usual way for a MULTI module (for example the module's USB bootloader
  with your normal MULTI flashing tool). Keep the firmware file you run now, so you can load it back afterwards for
  flying. The dedicated HOPDIAG receive firmware is NOT needed for this recorder; its hardware validation is a separate
  track.

  "Expected", not "tested": this build has not yet been validated by a physical capture. Your F35 session is that test.

  When the page connects while the module starts, it shows the version the module reports. A matching version (1.3.4.77)
  is consistent with the expected build but does NOT prove it: other builds can report the same version. What proves
  the file is its SHA-256 (Check-Firmware-File.cmd); what is on the module is the file you loaded. If the module was
  already running when the page connected, no version is shown; that is normal.

Before you start
  * Propellers off or motors unplugged, aircraft on the table, for the whole session.
  * The IRX4 runs the firmware above (or the XN297Dump debug build you used for the October F35 logs; the page says
    which version it sees, when it can).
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
  Check-Firmware-File.cmd      check a firmware .bin against the expected build (reads the file only)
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
        "README-FIRST.txt": crlf(README.format(ver=SPEC["version"], sha=sha, fw_name=FW["name"], fw_bytes=FW["bytes"],
                                                fw_sha=FW["sha256"], fw_source=FW["source"], fw_build=FW["build"],
                                                fw_version=FW["version"])),
        "check_firmware_file.py": CHECK_FW_PY,
        "Check-Firmware-File.cmd": crlf(CHECK_FW_CMD),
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
