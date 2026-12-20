#!/usr/bin/env python3
"""Builds the Windows contributor package of the SAYZON aircraft recorder.

  python3 tools/make_contributor_package.py --firmware PATH_TO_0.3.1_BIN OUT_DIR

Contents: one launcher (Start-Recorder.cmd), the illustrated instructions (README.html), the firmware restoration
instructions (RESTORE-FIRMWARE.html), the receive-only module firmware 0.3.1 (Codex reproducible build eb88faa, checked
by its SHA-256, renamed HDNG031.bin for the SD card) with a read-only check, the application in contributor mode only
(recorder page, built-in SAYZON profile, discovery engine, receive-only IRX4 link), the frozen S03 regression and the
contributor workflow test, licences, SHA256SUMS. Files are taken from git (clean tree).

Left out on purpose: the full collections page, the offline TX service (host/tx, hdng_tx.py), the MPM-v2 bench adapter
and tools, every third-party firmware tool except the pyserial library, every other firmware image (0.2.0 and the
withdrawn 0.3.0 are refused by name and hash)."""
import hashlib
import io
import os
import re
import subprocess
import sys
import zipfile

R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(R, "tools"))
FW_SHA = "d852e201b1afcae492f6a38d81d88d95423b6fec57dd28274f92416e846c0790"
FW_BYTES = 27400
FW_REFUSED = {"4287b5e85ae81353ed1dde3c8ca8003049780328fa77f639b4bd020a9a9103e8": "0.2.0 (EdgeTX refuses it)",
              "1a718d16092511b1df5a5b981c80e45784f6038c0d4412d8514f9aa67d59c72c": "0.3.0 (withdrawn)"}
STAMP = (2026, 12, 19, 0, 0, 0)

KEEP = ("app/hdng_app.py", "app/recorder.html", "sim/",
        "host/hdcoll/", "host/passive/", "host/irx4/", "host/capture_ng/", "host/instruments/caps3.py", "host/instruments/caps/",
        "host/instruments/capture_analysis.py", "host/instruments/clockmap.py", "host/imports/", "host/hypotheses/",
        "host/xn297probe/", "host/blindrf/", "host/encoding/", "host/autodiscover/", "host/hdpipeline/",
        "host/third_party/mpmv2_cb6da60/lib/pyserial/", "host/third_party/hopdiag_fingerprints/", "host/third_party/hopdiag_fingerprints_db/",
        "host/tests/test_c1_hw_s03.py", "host/tests/test_contrib_recorder.py", "host/tests/test_contrib_evidence_only.py", "host/tests/test_c1_hw_p050.py", "host/tests/test_contrib_scan.py", "host/tests/test_irx4_continuous.py", "host/tests/test_frame_classes.py", "host/tests/test_c1_hw_p051.py", "host/tests/test_ng_reader.py", "host/tests/test_ng_segments.py", "host/tests/test_ng_readerlink.py", "host/tests/test_recorder_integrity_gate.py", "host/tests/test_ng_transition_p51.py", "host/tests/test_recorder_raw_export.py", "host/tests/test_ng_channel_validation.py", "host/tests/test_recorder_reconnect_store.py", "tools/reanalyse_xn297_session.py", "tests/fixtures/c1_hw_20261219/",
        "THIRD_PARTY.md")
DROP = ("host/tx/", "host/hdng_tx.py", "host/mpmv2_tools/", "host/instruments/mpmv2_bench_adapter.py", "app/ui.html")
FORBIDDEN_FILES = re.compile(r"(^|/)(tx|mpmv2_tools)/|hdng_tx\.py|mpmv2_bench_adapter|ui\.html$|\.bin$")

START = r'''@echo off
rem SAYZON aircraft recorder: local, receive-only. Opens the recorder page in your browser. Close this window to stop.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python app\hdng_app.py --contributor %*
) else (
  py -3 app\hdng_app.py --contributor %*
)
if errorlevel 1 pause
'''
CHECK_FW_CMD = r'''@echo off
rem Checks firmware\HDNG031.bin against its SHA-256 (reads the file only; flashes nothing).
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (python check_firmware.py) else (py -3 check_firmware.py)
pause
'''
CHECK_FW_PY = '''"""Reads HDNG031.bin and compares it with the expected SHA-256 and size. Opens no port, flashes nothing."""
import hashlib, os
p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "HDNG031.bin")
d = open(p, "rb").read() if os.path.isfile(p) else b""
ok = hashlib.sha256(d).hexdigest() == "%s" and len(d) == %d
print("HDNG031.bin: %%d bytes, SHA-256 %%s" %% (len(d), hashlib.sha256(d).hexdigest()))
print("OK: this is the HOPDIAG-NG receive-only firmware 0.3.1 (hdng-rx)" if ok else "NOT OK: do not flash this file; unzip the package again")
''' % (FW_SHA, FW_BYTES)
FW_README = """HDNG031.bin  HOPDIAG-NG receive-only IRX4 Plus firmware (hdng-rx) 0.3.1
SHA-256  %s
Size     %d bytes
Source   avgbob/rc-protocol-lab, branch research/hopdiag-ng-irx4-beta, source dd3606e; reproducible Windows build
         eb88faa (EdgeTX MULTI signature multi-x00001bfd-00030100). Physically exercised on an IRX4 Plus with EdgeTX
         2.11.4 (installed with Flash ext. Multi, identified as RECEIVE-ONLY hdng-rx 0.3.1, tx=never).
This firmware never transmits. Restore your normal MULTI firmware afterwards: see ..\\RESTORE-FIRMWARE.html.
""" % (FW_SHA, FW_BYTES)


def git_files():
    out = subprocess.run(["git", "ls-files"], cwd=R, capture_output=True, text=True, check=True).stdout.split("\n")
    return [f for f in out if f and f.startswith(KEEP) and not f.startswith(DROP) and "__pycache__" not in f]


def main():
    args = sys.argv[1:]
    fw = args[args.index("--firmware") + 1]
    out = [a for i, a in enumerate(args) if a != "--firmware" and (i == 0 or args[i - 1] != "--firmware")][0]
    fwd = open(fw, "rb").read()
    h = hashlib.sha256(fwd).hexdigest()
    if h in FW_REFUSED:
        raise SystemExit("refused firmware image: %s" % FW_REFUSED[h])
    if h != FW_SHA or len(fwd) != FW_BYTES:
        raise SystemExit("firmware is not the 0.3.1 build eb88faa (sha256 %s, %d bytes)" % (h, len(fwd)))
    import build_recorder_page as BP  # noqa: PLC0415
    if open(os.path.join(R, "app", "recorder.html"), encoding="utf-8").read() != BP.build():
        raise SystemExit("app/recorder.html is not up to date: run tools/build_recorder_page.py")
    sys.path.insert(0, os.path.join(R, "app"))
    ver = re.search(r'VERSION = "([^"]+)"', open(os.path.join(R, "app", "hdng_app.py"), encoding="utf-8").read()).group(1)
    name = "SAYZON-Recorder-%s" % ver
    files = git_files()
    bad = [f for f in files if FORBIDDEN_FILES.search(f)]
    if bad:
        raise SystemExit("forbidden files selected: %s" % bad)
    extra = {
        "Start-Recorder.cmd": START.replace("\n", "\r\n").encode(),
        "README.html": open(os.path.join(R, "contrib", "recorder", "package", "README.html"), "rb").read(),
        "RESTORE-FIRMWARE.html": open(os.path.join(R, "contrib", "recorder", "package", "RESTORE-FIRMWARE.html"), "rb").read(),
        "firmware/HDNG031.bin": fwd,
        "firmware/HDNG031.txt": FW_README.replace("\n", "\r\n").encode(),
        "firmware/Check-Firmware.cmd": CHECK_FW_CMD.replace("\n", "\r\n").encode(),
        "firmware/check_firmware.py": CHECK_FW_PY.encode(),
        "LICENSE": open(os.path.join(R, "..", "LICENSE"), "rb").read(),
    }
    os.makedirs(out, exist_ok=True)
    zp = os.path.join(out, name + ".zip")
    sums = []

    def put(z, f, data):
        zi = zipfile.ZipInfo("%s/%s" % (name, f), date_time=STAMP)
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = 0o644 << 16
        z.writestr(zi, data)
        sums.append("%s  %s" % (hashlib.sha256(data).hexdigest(), f))
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(files):
            put(z, f, open(os.path.join(R, f), "rb").read())
        for f in sorted(extra):
            put(z, f, extra[f])
        put(z, "SHA256SUMS.txt", ("\n".join(sums) + "\n").encode())
    zh = hashlib.sha256(open(zp, "rb").read()).hexdigest()
    open(os.path.join(out, name + ".zip.sha256"), "w").write("%s  %s.zip\n" % (zh, name))
    print("%s  %s.zip  (%d files, %d bytes)" % (zh, name, len(files) + len(extra), os.path.getsize(zp)))
    return zp


if __name__ == "__main__":
    main()
