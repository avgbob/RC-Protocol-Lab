"""Run the passive engine against the acceptance corpus (replay). The replay operator performs the operator's
actions by selecting the corpus phase the operator declared; it knows nothing about the protocol."""
from __future__ import annotations
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import instruments as I  # noqa
import engine as E  # noqa


class ReplayOperator:
    def __init__(self, corpus_root):
        st = json.load(open(os.path.join(corpus_root, "states.json"), encoding="utf-8"))
        self.ctl = st.get("controls", {})
        self.log = []

    def __call__(self, phase, prompt, controls=None):
        target = phase
        if controls is not None:
            m = [k for k, v in self.ctl.items() if v == controls]
            target = m[0] if m else phase
        self.log.append({"engine_phase": phase, "prompt": prompt, "corpus_phase": target})
        self.inst.phase = target
        return True


def run(corpus_root, controls, progress=None, seconds=4.0, q11_seed_mode="evidence"):
    inst = I.ReplayInstrument(corpus_root)
    op = ReplayOperator(corpus_root)
    op.inst = inst
    eng = E.Engine(inst, op, controls=controls, progress=progress, seconds=seconds)
    eng.q11_seed_mode = q11_seed_mode
    res = eng.run()
    res["replay"] = {"corpus": os.path.basename(os.path.abspath(corpus_root)), "operator": op.log,
                     "segments_used": sorted("%s#%d" % k for k in inst.used)}
    return res


if __name__ == "__main__":
    root = sys.argv[1]
    out = sys.argv[2]
    res = run(root, [("throttle", "oneway"), ("steering", "centred")],
              progress=lambda r: print("[%6.1fs] %-14s %s" % (r["t_s"], r["stage"], r["msg"])[:230], flush=True))
    json.dump(res, open(out, "w"), indent=1, default=lambda o: o.hex() if isinstance(o, bytes) else str(o))
