#!/usr/bin/env python3
"""R-01 reproduction: same-chunk APPLY+STOP cancellation depends on reply length and USB output backpressure.
For each image and each host acceptance per call (bytes taken from the module's USB TX per service call), counts the
radio restarts caused by '5 APPLY <h>' and '6 STOP' delivered in ONE USB chunk. The F001 contract says: 0.
    python3 takeover/verification/repro_r01_backpressure.py --nm <nm> NAME=ELF [NAME=ELF ...]"""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import repro_usbctl1 as R  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--nm", required=True); ap.add_argument("images", nargs="+")
ap.add_argument("--json"); a = ap.parse_args()
out = {}
for spec in a.images:
    name, elf = spec.split("=", 1); out[name] = {}
    for acc in (64, 48, 32, 16, 8):
        m = R.Module(elf, a.nm); h = R.arm_validate(m); m.e.tx_accept = acc
        r0 = m.restarts; m.send(f"5 APPLY {h}", "6 STOP", passes=1)
        for _ in range(6): m.service_pass()
        out[name][acc] = m.restarts - r0
    print(name, out[name])
if a.json: Path(a.json).write_text(json.dumps(out, indent=1) + "\n")
