#!/usr/bin/env python3
"""Build the P-51 "channels or ID" test image (fw=p51r2t3): the published e3 image plus receiver numbers 10, 11 and 12.

Run it with a clean checkout of this repository at commit e43b5d81638025602a57501a5a5345d1e4620427:

    python3 build.py --repo <checkout> --board <STM32F1 1.3.1> --gcc <xPack 8.3.1-1.4 bin> --out <dir>

Same pinned recipe as e3. The e3 source is copied, three preset rows are added, one of them with the stock channels put in, and the firmware name is changed; the source
in the tree is not touched. Receiver numbers 0 to 9 keep their e3 rows. The computer's RXnn presets stay 0 to 9."""
import argparse, json, shutil, sys, tempfile
from pathlib import Path

NAME = "P51_T3_CHANNELS_OR_ID_AETR.bin"
LAST = "\t{0x08, 0x14, 14, false, false, false, true }  // RX09 RX00 with power-down after each A1 (conditional)\n"
NEW = (LAST.replace("true }  //", "true }, //") +
       "\t{0x09, 0x0B, 14, false, false, false, false}, // RX10 RX01's first ID byte on RX05's channels\n"
       "\t{0x41, 0x17, 14, false, false, false, false}, // RX11 RX05's first ID byte on RX01's channels\n"
       "\t{0x41, 0x0F, 14, false, false, false, false}  // RX12 RX05's exact ID, sent on RX01's channels\n")
HOPS = "\tF35_set_hops();\n\t#ifdef P51_USB_CONTROL\n"
EDITS = [(LAST, NEW), (HOPS, HOPS.replace("();\n", "();\n\tif(p51_preset == 12) SGF22_set_hops(3, 0);\t// row 3: 21,52,36,68\n", 1)),
         ('#define P51CTL_FW_ID "p51r2e3"', '#define P51CTL_FW_ID "p51r2t3"')]

ap = argparse.ArgumentParser()
for x in ("--repo", "--board", "--gcc", "--out"):
    ap.add_argument(x, required=True)
a = ap.parse_args()
repo = Path(a.repo).resolve()
sys.path.insert(0, str(repo / "p51-v13"))
import build_bench_reproducible as recipe  # noqa: E402

tree = repo / "hopdiag-usb-audit/fw/control5-src/Multiprotocol"
with tempfile.TemporaryDirectory() as td:
    src = Path(td) / "Multiprotocol"
    shutil.copytree(tree, src)
    f = src / "SGF22_nrf24l01.ino"
    text = f.read_bytes().decode()
    for old, new in EDITS:
        if text.count(old) != 1:
            raise SystemExit(f"expected this line once: {old!r}")
        text = text.replace(old, new)
    f.write_bytes(text.encode())
    mine = src / "_MyConfig.h"
    mine.write_text(mine.read_text() + "#define P51_USB_CONTROL\n")
    sys.argv = ["build", "--board", a.board, "--gcc", a.gcc, "--out", a.out, "--name", NAME,
                "--label", "BENCH TEST BUILD, CHANNELS OR ID: NOT A FLIGHT RELEASE, HARDWARE-UNVALIDATED",
                "--src", str(src), "--src-tree", str(tree),
                "--ldflag=-Wl,--wrap=usb_cdcacm_set_hooks", "--ldflag=-Wl,--wrap=SetDeviceAddress"]
    recipe.main()
record = Path(a.out) / "BENCH_PROVENANCE.json"
data = json.loads(record.read_text())
data["base"] = "p51r2e3 source (control5-src) with the edits in build.py"
record.write_text(json.dumps(data, indent=2) + "\n")
