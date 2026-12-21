#!/usr/bin/env python3
"""Build USBCTL1 with an IV patch applied, using the pinned recipe. Nothing in the tree is modified.
    python3 build_patched.py --patch ../patches/IV-F001-F003_usbctl1.patch --board B --gcc G --out DIR"""
import argparse, hashlib, shutil, subprocess, sys, tempfile
from pathlib import Path
LAB = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(); ap.add_argument("--patch", required=True); ap.add_argument("--board", required=True)
ap.add_argument("--gcc", required=True); ap.add_argument("--out", required=True); ap.add_argument("--define", default="#define P51_USB_CONTROL")
a = ap.parse_args()
with tempfile.TemporaryDirectory() as td:
    src = Path(td) / "Multiprotocol"; shutil.copytree(LAB / "hopdiag-usb-audit/fw/control-src/Multiprotocol", src)
    subprocess.run(["patch", "-s", "-p1", "-d", str(src), "-i", str(Path(a.patch).resolve())], check=True)
    if a.define: (src / "_MyConfig.h").write_text((src / "_MyConfig.h").read_text() + a.define + "\n")
    out = Path(a.out).resolve()
    r = subprocess.run([sys.executable, str(LAB / "p51-v13/build_bench_reproducible.py"), "--board", a.board, "--gcc", a.gcc, "--out", str(out),
                        "--name", "USBCTL1_IV.bin", "--label", "IV PROPOSAL, NOT FOR HARDWARE", "--src", str(src)], capture_output=True, text=True)
    if r.returncode: sys.exit(r.stdout + r.stderr + (out / "build.log").read_text()[-3000:])
img = (out / "USBCTL1_IV.bin").read_bytes()
print(len(img), hashlib.sha256(img).hexdigest())
