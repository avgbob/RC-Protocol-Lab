#!/usr/bin/env python3
"""HOPDIAG-NG AUTO DISCOVER on real mpm-v2 bench dongles (Sonoff ZBDongle-P), passive, receive-only.

  python hdng_auto.py --mpmv2 <mpm-v2 checkout> --port COM7 [--port COM8 ...] --out <folder>

Nothing about the transmitter is supplied. The program asks you to switch the transmitter off, then on, and does
the rest. Everything the dongles print is saved (transcripts, one per dongle, flushed line by line), plus the report
(JSON + text) and a reproducible capture package (zip). Commands that transmit are refused by the adapter.
Motors physically disconnected; the aircraft as you choose (off = bind beacons only, bound = flight traffic)."""
import argparse
import json
import os
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "instruments"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mpmv2", required=True, help="mpm-v2 checkout (its tools/bench/mpm_bench.py is used unmodified)")
    ap.add_argument("--port", action="append", required=True, help="dongle serial port; repeat for more dongles")
    ap.add_argument("--out", required=True, help="output folder (created; existing files are never overwritten)")
    a = ap.parse_args()
    os.environ["MPMV2_DIR"] = a.mpmv2
    sys.path.insert(0, os.path.join(a.mpmv2, "lib", "pyserial"))
    import mpmv2_bench_adapter as ad
    from hdpipeline import auto
    from autodiscover import report as rp
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out = os.path.join(a.out, "AUTO_%s" % stamp)
    os.makedirs(out, exist_ok=False)
    insts, files = [], []
    for k, port in enumerate(a.port):
        tp = os.path.join(out, "transcript_dongle%d.log" % k)
        tf = open(tp, "x", encoding="utf-8", buffering=1)
        files.append(tp)
        inst = ad.Mpmv2Bench(ad.open_bench(port, tf), "dongle%d" % k,
                             os.path.join(HERE, "instruments", "caps", "mpmv2-bench-zbdongle-p.json"))
        info = inst.identify()
        print("dongle%d on %s: %s" % (k, port, " ".join("%s=%s" % kv for kv in info.items() if kv[0] in ("dev", "sniffer", "chip"))))
        insts.append(inst)

    def operator(text):
        input("\n>>> %s\n    Press Enter when done... " % text)

    res = auto.Session(insts, operator).run()
    rep = rp.build(res, ["%s %s" % (i.id, " ".join("%s=%s" % kv for kv in i.info.items() if kv[0] in ("dev", "sniffer"))) for i in insts])
    print(rep["text"])
    lines = res.pop("_member_lines", {})
    json.dump(res, open(os.path.join(out, "session.json"), "x"), indent=1, default=str)
    json.dump(rep, open(os.path.join(out, "report.json"), "x"), indent=1, default=str)
    open(os.path.join(out, "report.txt"), "x").write(rep["text"] + "\n")
    rp.write_csv(rep, lines, os.path.join(out, "packets.csv"), os.path.join(out, "packet_streams.csv"))
    exported = ["session.json", "report.json", "report.txt", "packets.csv", "packet_streams.csv"]
    try:                                   # offline dashboard (single self-contained HTML page)
        import subprocess
        subprocess.run([sys.executable, os.path.join(HERE, "..", "gui", "build_dashboard.py"), os.path.join(out, "dashboard.html"),
                        "--auto", os.path.join(out, "report.json"), "--banner", "hw"], check=True, stdout=subprocess.DEVNULL)
        exported.append("dashboard.html")
    except Exception as e:
        print("dashboard not generated:", e)
    for i in insts:
        try:
            i.cmd("stop")
        except Exception:
            pass
    with zipfile.ZipFile(os.path.join(out, "capture_package.zip"), "x", zipfile.ZIP_DEFLATED) as z:
        for f in files + [os.path.join(out, n) for n in exported]:
            z.write(f, os.path.basename(f))
    print("\nSaved in %s" % out)


if __name__ == "__main__":
    main()
