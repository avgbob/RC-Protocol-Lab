"""Build emitter-analysis observations from verbatim capture logs (corpus segments): decode every frame with a
configuration found by discovery (or supplied for regression), key it by its plaintext."""
from __future__ import annotations
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "blindrf")]
import analysis as an  # noqa
import engine as E  # noqa


def observations(segments, cell, key=lambda pt: pt.hex()):
    eng = E.Engine.__new__(E.Engine)
    eng.k = {"cell": cell}
    obs = []
    for s in segments:
        caps = an.parse_raw([e for e in s.events if e.startswith("@raw")])
        for c in caps:
            c["_sync"] = s.config.get("sync") or ""
        out, st = E.Engine.transfer(eng, caps, cell)
        w = s.command.split()
        t = [c["t"] for c in caps if "t" in c]
        obs.append({"channel": s.config["ch"], "source": "%s#%d" % (s.source, s.index), "raw": len(caps),
                    "squelch_dbm": -int(w[2]) if len(w) > 2 else None,
                    "duration_s": None,
                    "frames": [{"t": o["t"], "rssi": o.get("rssi"), "key": key(o["plaintext"]),
                                "verr": o["viterbi_errors"]} for o in out]})
    return obs
