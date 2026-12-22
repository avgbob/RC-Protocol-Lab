#!/usr/bin/env python3
"""Build the firmware variants of this audit with the pinned R2 recipe (p51-v13/build_bench_reproducible.py).

    python3 build_variants.py --board <STM32F1/1.3.1> --gcc <xpack bin> --out <dir> [--only NAME ...]

Variants (each a separate image; nothing is combined unless named so):
  r2          p51-v13/buildsrc unchanged                         must be e41004b8 (the published R2)
  ctl-off     fw/control-src, P51_USB_CONTROL not defined        must be byte-identical to r2
  ctl-on      fw/control-src + '#define P51_USB_CONTROL'         USBCTL2 (c2): optional computer control, IV-F001..F003/F012 corrected
              (c1 = 510b8ec1 is preserved in fw/images/ctl-on and rebuilt from git ac04210 by test_release_images)
  tfix-off    fw/timerfix-src, P51_TIMER_FIX not defined         must be byte-identical to r2
  tfix        fw/timerfix-src + '#define P51_TIMER_FIX'          R2 + TIMER2 correction only; no control code
  codex-ctl   p51-v13/buildsrc + '#define P51_CONTROL_USB'       Codex P51_CTRL_1 bench image, must be 769b51ad
The '+define' variants are built from a temporary copy whose _MyConfig.h gains one line; nothing in the tree changes."""
import argparse, hashlib, json, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
RECIPE = LAB / "p51-v13/build_bench_reproducible.py"
R2_SHA = "e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4"
TFIX1_SHA = "b3be0d3549e1cc2467e16f4c4c9e8a101b8d378d749ebb320289f8f16557f26b"
USBCTL2_SHA = "5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2"
CODEX_CTL_SHA = "769b51ad3050e33961a95fe9152ebd61fd82e4c7d939bc17922f4018f503a4db"  # p51-v13/computer-control-bench
VARIANTS = {
    "r2": (LAB / "p51-v13/buildsrc/Multiprotocol", None),
    "ctl-off": (HERE / "control-src/Multiprotocol", None),
    "ctl-on": (HERE / "control-src/Multiprotocol", "#define P51_USB_CONTROL"),
    "tfix-off": (HERE / "timerfix-src/Multiprotocol", None),
    "tfix": (HERE / "timerfix-src/Multiprotocol", "#define P51_TIMER_FIX"),
    # instrumented timing builds (P51_TIMING_INSTR, takeover/timing): same probes in all three
    "r2-ti": (LAB / "p51-v13/buildsrc/Multiprotocol", "#define P51_TIMING_INSTR"),
    "tfix-ti": (HERE / "timerfix-src/Multiprotocol", "#define P51_TIMER_FIX\n#define P51_TIMING_INSTR"),
    "ctl-ti": (HERE / "control-src/Multiprotocol", "#define P51_USB_CONTROL\n#define P51_TIMING_INSTR"),
    # EXPERIMENTAL c3x (USB connection latch; takeover/verification/RECONNECT_LATCH_C3X.md): opt-in, not a candidate
    "ctl3x": (HERE / "control3x-src/Multiprotocol", "#define P51_USB_CONTROL"),
    # c3x + the timing probes: instrumentation kept separately identifiable from the functional change (ctl3x)
    "ctl3x-ti": (HERE / "control3x-src/Multiprotocol", "#define P51_USB_CONTROL\n#define P51_TIMING_INSTR"),
    # USBCTL3 (c4) CANDIDATE: commit point, output queue, bus-reset boundary, autobind (CONTROL_PROTOCOL.md §3.2)
    "ctl4": (HERE / "control4-src/Multiprotocol", "#define P51_USB_CONTROL"),
    "ctl4-off": (HERE / "control4-src/Multiprotocol", None),
    # Milestone E FINAL BUILD, fw=p51r2e3 (runtime candidates, CFG readback, computer-initiated bind) on the accepted USBCTL3
    # c4 r3: submitted for review, not accepted, never flashed. Development images from earlier states of this tree:
    # fw=p51r2e1 (8b97eecd) at 5fdfedc, fw=p51r2e2 (206e1528) at 933c493.
    "e3": (HERE / "control5-src/Multiprotocol", "#define P51_USB_CONTROL"),
    "e3-off": (HERE / "control5-src/Multiprotocol", None),
    # USBCTL3 c4 r3 CORRECTIVE candidate (RA-01, RA-02 of the c4 r2 independent acceptance); c4 r2 tree unchanged
    "ctl4r3": (HERE / "control4r3-src/Multiprotocol", "#define P51_USB_CONTROL"),
    "ctl4r3-off": (HERE / "control4r3-src/Multiprotocol", None),
    "codex-ctl": (LAB / "p51-v13/buildsrc/Multiprotocol",
                  "#define P51_CONTROL_USB  // bench-only optional USB ownership; ENTER required"),
}
NAMES = {"r2": "P51_R2_REBUILD.bin", "ctl-off": "P51_R2_CTL_COMPILED_OUT.bin",
         "ctl-on": "P51_R2_USBCTL2_BENCH_ONLY_HW_UNVALIDATED_AETR.bin", "tfix-off": "P51_R2_TFIX_COMPILED_OUT.bin",
         "tfix": "P51_R2_TFIX1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
         "codex-ctl": "P51_COMPUTER_CONTROL_BENCH_UNVALIDATED_AETR.bin",
         "ctl3x": "P51_R2_USBCTL3X_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin",
         "ctl3x-ti": "P51_R2_USBCTL3X_TI1_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin",
         "ctl4": "P51_R2_USBCTL3_C4_CANDIDATE_HW_UNVALIDATED_AETR.bin", "ctl4-off": "P51_R2_CTL4_COMPILED_OUT.bin",
         "e3": "P51_R2_E3_SUBMITTED_HW_UNVALIDATED_AETR.bin", "e3-off": "P51_R2_E3_COMPILED_OUT.bin",
         "ctl4r3": "P51_R2_USBCTL3_C4R3_CANDIDATE_HW_UNVALIDATED_AETR.bin", "ctl4r3-off": "P51_R2_CTL4R3_COMPILED_OUT.bin",
         "r2-ti": "P51_R2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
         "tfix-ti": "P51_R2_TFIX1_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
         "ctl-ti": "P51_R2_USBCTL2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin"}


LDFLAGS = {"ctl3x": ["-Wl,--wrap=usb_cdcacm_set_hooks"], "ctl3x-ti": ["-Wl,--wrap=usb_cdcacm_set_hooks"],
           "ctl4": ["-Wl,--wrap=usb_cdcacm_set_hooks", "-Wl,--wrap=SetDeviceAddress"],
           "e3": ["-Wl,--wrap=usb_cdcacm_set_hooks", "-Wl,--wrap=SetDeviceAddress"],
           "ctl4r3": ["-Wl,--wrap=usb_cdcacm_set_hooks", "-Wl,--wrap=SetDeviceAddress"]}   # chains Maple's CDC hook (see control3x-src glue)


LABELS = {"e3": "FINAL BUILD, SUBMITTED FOR REVIEW: NOT ACCEPTED, HARDWARE-UNVALIDATED, NEVER FLASHED"}
# control5-src carries the received-length fix (CF-17) in XN297_EMU.ino, so its control-disabled build differs from R2 by
# exactly that file. e3-off puts R2's file back: the comparison then still proves that the control code adds nothing.
SWAP = {"e3-off": {"XN297_EMU.ino": HERE / "control4r3-src/Multiprotocol/XN297_EMU.ino"}}


def build(name, board, gcc, out):
    src, define = VARIANTS[name]
    if not src.is_dir():
        return {"variant": name, "skipped": "source missing"}
    with tempfile.TemporaryDirectory() as td:
        s = src
        if define or name in SWAP:
            s = Path(td) / "Multiprotocol"; shutil.copytree(src, s)
            if define: cfg = s / "_MyConfig.h"; cfg.write_text(cfg.read_text() + define + "\n")
            for f, other in SWAP.get(name, {}).items(): shutil.copyfile(other, s / f)
        o = out / name
        r = subprocess.run([sys.executable, str(RECIPE), "--board", board, "--gcc", gcc, "--out", str(o), "--name", NAMES[name],
                            "--label", LABELS.get(name, "BENCH-ONLY, HARDWARE-UNVALIDATED")] + ([] if name == "r2" else ["--src", str(s)])
                           + [f"--ldflag={f}" for f in LDFLAGS.get(name, [])] + ["--src-tree", str(src)],
                           capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"{name}: build failed\n{r.stdout}\n{r.stderr}\n" + (o / "build.log").read_text()[-4000:])
    img = (o / NAMES[name]).read_bytes()
    return {"variant": name, "binary": NAMES[name], "bytes": len(img), "sha256": hashlib.sha256(img).hexdigest(),
            "headroom": 120808 - len(img), "define": define, "source": str(src.relative_to(LAB))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True); ap.add_argument("--gcc", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    default = [n for n in VARIANTS if n not in ("codex-ctl", "ctl3x", "ctl3x-ti", "ctl4", "ctl4-off", "ctl4r3", "ctl4r3-off", "e3", "e3-off") and not n.endswith("-ti")]  # opt-in: --only codex-ctl / *-ti
    res = [build(n, a.board, a.gcc, out) for n in (a.only or default)]
    by = {r["variant"]: r for r in res}
    if "r2" in by: assert by["r2"]["sha256"] == R2_SHA, "R2 rebuild differs from the published image"
    if "tfix-off" in by: assert by["tfix-off"]["sha256"] == R2_SHA, "compiled-out timer fix is not byte-identical to R2"
    if "tfix" in by: assert by["tfix"]["sha256"] == TFIX1_SHA, "TFIX1 changed: instrumentation hooks must be inert when off"
    if "ctl-on" in by: assert by["ctl-on"]["sha256"] == USBCTL2_SHA, "USBCTL2 changed: instrumentation hooks must be inert when off"
    if "codex-ctl" in by: assert by["codex-ctl"]["sha256"] == CODEX_CTL_SHA, "Codex control image does not reproduce"
    if "e3-off" in by: assert by["e3-off"]["sha256"] == R2_SHA, "compiled-out e3 control build is not byte-identical to R2"
    if "ctl4r3-off" in by: assert by["ctl4r3-off"]["sha256"] == R2_SHA, "compiled-out c4 r3 control build is not byte-identical to R2"
    if "ctl4-off" in by: assert by["ctl4-off"]["sha256"] == R2_SHA, "compiled-out c4 control build is not byte-identical to R2"
    if "ctl-off" in by: assert by["ctl-off"]["sha256"] == R2_SHA, "compiled-out control build is not byte-identical to R2"
    (out / "variants.json").write_text(json.dumps(res, indent=1) + "\n")
    for r in res:
        print(json.dumps(r))


if __name__ == "__main__":
    main()
