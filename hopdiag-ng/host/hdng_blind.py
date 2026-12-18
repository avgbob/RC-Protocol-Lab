#!/usr/bin/env python3
"""HOPDIAG-NG blind discovery of an UNFAMILIAR transmitter with mpm-v2 bench dongles (Sonoff ZBDongle-P),
receive-only. Nothing about the transmitter is supplied.

  python hdng_blind.py --mpmv2 <mpm-v2 checkout> --port COM7 [--port COM8 ...] --out <folder> [--budget 600]
  python hdng_blind.py --mpmv2 <...> --port COM7 --out <folder> --extend <earlier BLIND_... folder>

The program asks you to switch the transmitter off, then on, then works alone: survey, burst timing, bandwidth,
a planner-driven search over bit rates and sync types, framing and CRC search, membership, timing, fields.
Everything goes into a new BLIND_<date>_<time> folder (nothing is ever overwritten):
  transcript_dongle<N>.log   every line sent and received, flushed line by line
  acquisitions/A<nnn>.txt    the verbatim lines of each acquisition (failed and refused ones included)
  progress.jsonl             the live progress records
  blind_result.json          all observations, tests, outcomes, labels
  blind_summary.txt          the text summary
  state.json                 what --extend needs to continue
  FREEZE.txt                 SHA-256 of every file; the files are then made read-only
Commands that transmit are refused by the adapter; this program never sends one."""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "instruments"))
sys.path.insert(0, os.path.join(HERE, "blindrf"))


def fmt(rec):
    u = rec.get("uncertainty")
    unc = ""
    if u:
        unc = " | rate uncertainty %.2f bits (%s)" % (u["entropy_bits"], ", ".join("%s %.2f" % t for t in u["top"]))
    return "[%6.1fs] %-14s | %s | acquisitions %d | valid frames %d%s" % (
        rec["t_s"], rec["stage"], rec["msg"], rec["acquisitions"], rec["valid_frames"], unc)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mpmv2", required=True, help="mpm-v2 checkout (its tools/bench/mpm_bench.py is used unmodified)")
    ap.add_argument("--port", action="append", required=True, help="dongle serial port; repeat for more dongles")
    ap.add_argument("--out", required=True, help="output folder (a new run folder is created inside)")
    ap.add_argument("--budget", type=float, default=600.0, help="seconds for the whole run (default 600)")
    ap.add_argument("--extend", help="continue from an earlier run folder (its files are not modified)")
    ap.add_argument("--staged", action="store_true",
                    help="staged validation: baseline, transmitter only, receiver binding, established link, guided "
                         "controls (one run, operator prompts between states)")
    ap.add_argument("--controls", default="",
                    help="staged runs: controls that exist, as name:oneway|centred, comma separated "
                         "(e.g. throttle:oneway,steering:centred). Guided capture then asks only for these")
    ap.add_argument("--layout", default="",
                    help="staged runs: a control layout instead of --controls: two_channel_aircraft, car, boat, "
                         "boat_reversible, tank_dual_stick, plane_4ch, multirotor_4ch")
    ap.add_argument("--no-matrix", action="store_true", help="staged runs: no combined control matrix")
    ap.add_argument("--note", default="", help="operator note stored with the run; NOT given to the discovery engine")
    a = ap.parse_args()
    os.environ["MPMV2_DIR"] = a.mpmv2
    sys.path.insert(0, os.path.join(a.mpmv2, "lib", "pyserial"))
    import mpmv2_bench_adapter as ad
    import session as bs
    import report as rp

    prior = None
    if a.extend:
        prior = json.load(open(os.path.join(a.extend, "state.json"), encoding="utf-8"))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out = os.path.join(a.out, "BLIND_%s%s" % (stamp, "_ext" if prior else ""))
    os.makedirs(os.path.join(out, "acquisitions"), exist_ok=False)
    insts, tfs = [], []
    for k, port in enumerate(a.port):
        tfs.append(open(os.path.join(out, "transcript_dongle%d.log" % k), "x", encoding="utf-8", buffering=1))
        inst = ad.Mpmv2Bench(ad.open_bench(port, tfs[-1]), "dongle%d" % k,
                             os.path.join(HERE, "instruments", "caps", "mpmv2-bench-zbdongle-p.json"))
        info = inst.identify()
        print("dongle%d on %s: %s" % (k, port, " ".join("%s=%s" % kv for kv in info.items()
                                                        if kv[0] in ("dev", "sniffer", "chip"))))
        insts.append(inst)
    prog = open(os.path.join(out, "progress.jsonl"), "x", encoding="utf-8", buffering=1)

    def progress(rec):
        print(fmt(rec), flush=True)
        prog.write(json.dumps(rec, default=str) + "\n")

    def operator(text):
        for i in insts:
            i.mark("operator: " + text)
        ans = input("\n>>> %s\n    Enter when done (or type text / s): " % text)
        if ans:
            for i in insts:
                i.mark("operator answer: " + ans)
        return ans

    if a.staged:
        import staged as sg
        ctl = [tuple(x.strip().split(":", 1)) for x in a.controls.split(",") if x.strip()] if a.controls else None
        if a.layout:
            if a.layout not in sg.LAYOUTS:
                raise SystemExit("--layout: one of %s" % ", ".join(sg.LAYOUTS))
            ctl = list(sg.LAYOUTS[a.layout])
        if ctl and any(len(c) != 2 or c[1] not in ("oneway", "centred") for c in ctl):
            raise SystemExit("--controls: name:oneway or name:centred, comma separated")
        s = sg.StagedValidation(insts, operator, progress, budget_tx=a.budget, budget_link=a.budget,
                                controls=ctl, matrix=not a.no_matrix)
        s.lines = s.shared["lines"]
    else:
        s = bs.BlindSession(insts, operator, progress, budget_s=a.budget, prior_state=prior)
    try:
        r = s.run()
    except KeyboardInterrupt:
        print("\nInterrupted: saving what was acquired.")
        r = s.r
        r["outcome"] = "INTERRUPTED by the operator"
    finally:
        for i in insts:
            try:
                i.cmd("stop")
            except Exception:
                pass
    r["run_id"] = os.path.basename(out)
    r["operator_note_not_used_by_engine"] = a.note
    r["budget_s"] = a.budget
    for aid, lines in s.lines.items():
        with open(os.path.join(out, "acquisitions", aid + ".txt"), "x", encoding="utf-8") as f:
            f.write("\n".join(lines) + ("\n" if lines else ""))
    rp.dump(os.path.join(out, "blind_result.json"), r)
    txt = rp.staged_text(r) if a.staged else rp.to_text(r)
    with open(os.path.join(out, "blind_summary.txt"), "x", encoding="utf-8") as f:
        f.write(txt + "\n")
    if not a.staged:
        rp.dump(os.path.join(out, "state.json"), {"run_id": r["run_id"], "stages": {k: v for k, v in r["stages"].items()
                                                                               if k in ("S1_survey", "S2_traces", "S3_bandwidth")},
                                                   "planner_history": r["stages"].get("S4_phy_search", {}).get("planner_history", [])})
    prog.close()
    for i in insts:
        try:
            i.b.close()
        except Exception:
            pass
    time.sleep(0.3)
    for tf in tfs:
        tf.close()
    fp, n = rp.freeze(out)
    print(txt)
    print("\nSaved and frozen (%d files hashed in FREEZE.txt): %s" % (n, out))


if __name__ == "__main__":
    main()
