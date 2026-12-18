#!/usr/bin/env python3
"""HOPDIAG-NG passive discovery (receive-only, deterministic).

  hdng_passive.py replay CORPUS_DIR [--out DIR]                 acceptance-corpus replay + report + evaluation
  hdng_passive.py live --port COM7 --mpmv2 MPMV2_DIR [--out DIR] [--controls throttle:oneway,steering:centred]
                                                                 the real bench (unmodified mpm-v2), console operator

Writes RUN folder: result.json (engine), report.{json,md,html}, evaluation.json (replay with manual findings),
transcript (live). Nothing is transmitted: the instrument back-end refuses any command that is not a receive command.
The guided-capture GUI (gui/guided_server.py) runs the same engine with browser prompts."""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "passive"), os.path.join(HERE, "instruments"), os.path.join(HERE, "blindrf")]
import engine as E  # noqa: E402
import evaluate as EV  # noqa: E402
import instruments as I  # noqa: E402
import replay_run as RR  # noqa: E402
import report as RP  # noqa: E402


def parse_controls(s):
    return [tuple(x.strip().split(":", 1)) for x in s.split(",") if x.strip()] if s else []


def fmt(r):
    return "[%6.1fs] %-14s %s" % (r["t_s"], r["stage"], r["msg"])


def open_live(port, mpmv2, transcript):
    os.environ["MPMV2_DIR"] = mpmv2                      # the adapter loads mpm-v2's tools/bench/mpm_bench.py from here
    sys.path.insert(0, os.path.join(mpmv2, "lib", "pyserial"))
    import mpmv2_bench_adapter as ad
    b = ad.Mpmv2Bench(ad.open_bench(port, transcript), "dongle0",
                      os.path.join(HERE, "instruments", "caps", "mpmv2-bench-zbdongle-p.json"))
    return b


def finish(res, out, corpus=None):
    json.dump(res, open(os.path.join(out, "result.json"), "w", encoding="utf-8"), indent=1,
              default=lambda o: o.hex() if isinstance(o, bytes) else str(o))
    res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    ev = None
    if corpus and os.path.exists(os.path.join(corpus, "manual_findings.json")):
        ev = EV.evaluate(res, json.load(open(os.path.join(corpus, "manual_findings.json"), encoding="utf-8")))
        json.dump(ev, open(os.path.join(out, "evaluation.json"), "w", encoding="utf-8"), indent=1)
    rep = RP.build(res, ev)
    return RP.write(rep, os.path.join(out, "report"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["replay", "live"])
    ap.add_argument("corpus", nargs="?")
    ap.add_argument("--port")
    ap.add_argument("--mpmv2", default=os.environ.get("MPMV2_DIR"))
    ap.add_argument("--out", default=".")
    ap.add_argument("--controls", default="throttle:oneway,steering:centred")
    ap.add_argument("--seconds", type=float, default=4.0)
    a = ap.parse_args()
    out = os.path.join(a.out, "PASSIVE_%s_%s" % (a.mode.upper(), time.strftime("%Y%m%d_%H%M%S")))
    os.makedirs(out, exist_ok=False)
    prog = open(os.path.join(out, "progress.jsonl"), "x", encoding="utf-8", buffering=1)

    def progress(r):
        print(fmt(r)[:240], flush=True)
        prog.write(json.dumps(r, default=str) + "\n")
    ctl = parse_controls(a.controls)
    if a.mode == "replay":
        res = RR.run(a.corpus, ctl, progress=progress, seconds=a.seconds)
        files = finish(res, out, a.corpus)
    else:
        if not a.port or not a.mpmv2:
            raise SystemExit("live: --port and --mpmv2 (or MPMV2_DIR) are required")
        tf = open(os.path.join(out, "transcript_dongle0.log"), "x", encoding="utf-8", buffering=1)
        inst = I.LiveInstrument(open_live(a.port, a.mpmv2, tf))

        def operator(phase, prompt, controls=None):
            inst.b.mark("operator: [%s] %s" % (phase, prompt))
            ans = input("\n>>> %s\n    Press Enter when done (s = skip): " % prompt)
            inst.b.mark("operator answer: %s" % (ans or "done"))
            return ans.strip().lower() != "s"
        eng = E.Engine(inst, operator, controls=ctl, progress=progress, seconds=a.seconds)
        res = eng.run()
        files = finish(res, out)
    print("\nRUN folder:", out)
    for f in files:
        print("  ", f)


if __name__ == "__main__":
    main()
