#!/usr/bin/env python3
"""Build the final Milestone E image (fw=p51r2e3) in one channel order.

Run it with a clean checkout of this repository at commit e43b5d81638025602a57501a5a5345d1e4620427:

    python3 build_channel_orders.py --repo <checkout> --board <STM32F1 1.3.1> --gcc <xPack 8.3.1-1.4 bin> --out <dir> --order TAER

Same pinned recipe as the published AETR image (p51-v13/build_bench_reproducible.py). Two things change with the order:
the channel-order line of _Config.h, and the channel-order field of the 24-byte MULTI signature. --order AETR must
reproduce the published AETR image byte for byte; the script stops if it does not."""
import argparse, json, re, shutil, sys, tempfile
from pathlib import Path

ORDERS = {"AETR": 0, "TAER": 17, "RETA": 18}          # field values from Binary_Signature.ino
AETR_SHA = "22e04745d1647f73c186cbda8ecd6a1efb98f66b64516ce9b9c463ad868cecd0"
BASE_FLAGS = 0x00001B81                               # signature flags of the published AETR image
LDFLAGS = ["-Wl,--wrap=usb_cdcacm_set_hooks", "-Wl,--wrap=SetDeviceAddress"]

ap = argparse.ArgumentParser()
for a in ("--repo", "--board", "--gcc", "--out"):
    ap.add_argument(a, required=True)
ap.add_argument("--order", required=True, choices=ORDERS)
a = ap.parse_args()

repo = Path(a.repo).resolve()
sys.path.insert(0, str(repo / "p51-v13"))
import build_bench_reproducible as recipe  # noqa: E402

name = f"P51_E3_{a.order}.bin"
flags = BASE_FLAGS | ORDERS[a.order] << 2
recipe.SIGNATURE = b"multi-x%08x-01030477" % flags
tree = repo / "hopdiag-usb-audit/fw/control5-src/Multiprotocol"
with tempfile.TemporaryDirectory() as td:
    src = Path(td) / "Multiprotocol"
    shutil.copytree(tree, src)
    cfg = src / "_Config.h"
    text, n = re.subn(rb"(?m)^#define AETR(?=\s*$)", b"#define " + a.order.encode(), cfg.read_bytes())
    if n != 1:
        raise SystemExit(f"expected one channel-order line in _Config.h, found {n}")
    cfg.write_bytes(text)
    mine = src / "_MyConfig.h"
    mine.write_text(mine.read_text() + "#define P51_USB_CONTROL\n")
    sys.argv = ["build", "--board", a.board, "--gcc", a.gcc, "--out", a.out, "--name", name,
                "--label", "FINAL MILESTONE E BUILD, " + a.order + " CHANNEL ORDER: NOT A FLIGHT RELEASE",
                "--src", str(src), "--src-tree", str(tree)] + [f"--ldflag={f}" for f in LDFLAGS]
    recipe.main()

record = Path(a.out) / "BENCH_PROVENANCE.json"
data = json.loads(record.read_text())
data["channel_order"] = a.order + (" (_Config.h default, unchanged)" if a.order == "AETR" else " (one line of _Config.h changed from AETR)")
if a.order == "AETR" and data["sha256"] != AETR_SHA:
    raise SystemExit("AETR does not reproduce the published image")
record.write_text(json.dumps(data, indent=2) + "\n")
