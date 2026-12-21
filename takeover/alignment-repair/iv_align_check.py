#!/usr/bin/env python3
"""Two-receiver alignment review (Codex 4e11088, capture_ng/experiment_live.py _monitor_d), run on the REAL code.

Same stock A0 frames (preserved hardware capture A048) on both simulated receivers, in three variants:
  identical   : receiver 2 sees byte-identical 32-byte buffers (what the existing test assumes)
  noise_tail  : identical packet bytes (0..16), independent receiver noise after the packet (bytes 17..31), as two
                physical radios would produce; in A048 bytes 20.. differ in every frame
  miss_first  : identical buffers, receiver 2 misses the first A0 (shows order-based pairing ambiguity)
Reports retune state, shared-pair count and the fitted offset (true offset is 0: both clocks equal here).
    python3 iv_align_check.py --lab <path to a takeover checkout>"""
import argparse, json, random, sys, tempfile, time
from pathlib import Path

ap = argparse.ArgumentParser(); ap.add_argument("--lab", required=True); a = ap.parse_args()
LAB = Path(a.lab).resolve()
for part in ("capture_ng", "irx4", "hdcoll"):
    sys.path.insert(0, str(LAB / "hopdiag-ng/host" / part))
from frames import decode_line                                   # noqa: E402
from experiment_live import LiveExperiment                       # noqa: E402
from simmodule import SimModule, SimTransport, replay_line_source  # noqa: E402
from store import Store                                          # noqa: E402

FIX = LAB / "hopdiag-ng/tests/fixtures/c1_hw_20261219/P51-R2-20261220-105630/captures"
a0 = [l for l in (FIX / "A048.lines").read_text().splitlines() if l.startswith("@raw") and decode_line(l)["class"] == "bind_a0"][:30]
op = (FIX / "A079.lines").read_text().splitlines()[0]
rng = random.Random(7)


def renoise(line):
    f = line.split(); b = bytearray.fromhex(f[3])
    for i in range(17, 32): b[i] = rng.randrange(256)   # A048: bytes 0-16 take 4 variants (packet); 17+ vary per frame
    f[3] = b.hex(); return " ".join(f)


def run(variant):
    src1 = [(200_000 + i * 15_910, l) for i, l in enumerate(a0)]
    if variant == "identical": src2 = list(src1)
    elif variant == "noise_tail": src2 = [(t, renoise(l)) for t, l in src1]
    else: src2 = src1[1:]
    src2 = src2 + [(800_000, op)]
    t1, t2 = SimTransport(SimModule(replay_line_source(src1), host_t0=0)), SimTransport(SimModule(replay_line_source(src2), host_t0=0))
    d = json.loads((LAB / "p51-v13/contributor-r2-run/p51_transition_capture.experiment.json").read_text())
    with tempfile.TemporaryDirectory() as td:
        s = Store(td).create("align").new_session("guided-experiment", {"kind": "SIMULATED"}, {})
        e = LiveExperiment(s, d, "SIM1", open_transport=t1.factory, secondary_port="SIM2", open_secondary=t2.factory,
                           now=t1.clock, reader_clock=t1.clock, secondary_clock=t2.clock)
        try:
            e.connect(); e.choose("D", optional=True); e.record(); e.now_prompt()
            end = time.monotonic() + 2
            while time.monotonic() < end and e.view().get("retune") != "r2_on_ch21": time.sleep(.02)
            v = e.view()
            return {"variant": variant, "retune": v.get("retune"), "shared_a0": v.get("shared_a0"),
                    "alignment": v.get("alignment")}
        finally:
            try: e.finish()
            except Exception: pass


res = [run(v) for v in ("identical", "noise_tail", "miss_first")]
print(json.dumps(res, indent=1))
