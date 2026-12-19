#!/usr/bin/env python3
"""Chip-family stages on the IRX4 back end (SIMULATION ONLY): the XN297 preamble capture for 1 Mbit/s links and the
A7105 second-chip check, with adversarial cases. Reports misses and false positives."""
import os
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, "..", "irx4"), os.path.join(H, "..", "passive"), os.path.join(H, "..", "..", "sim")]
import demo_worlds as dw  # noqa: E402
import engine as E  # noqa: E402
import extra_stages as XS  # noqa: E402
import instrument as IN  # noqa: E402
import link as L  # noqa: E402
import pysim  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def run(world, present=pysim.CHIPS):
    inst = IN.Irx4Instrument(L.Link(pysim.PySim(world, present=present)))
    eng = E.Engine(inst, lambda phase, prompt, controls=None: True, controls=[("throttle", "oneway"), ("steering", "centred")],
                   seconds=2.0, budget_acq=110)
    eng.run()
    blind = [dict(f) for f in eng.findings]
    XS.run(eng)
    kept = all(any(g["id"] == f["id"] and g["statement"] == f["statement"] for g in eng.findings) for f in blind
               if not (f["id"] == "rate" and f["label"] == "UNRESOLVED"))
    return {f["id"]: f for f in eng.findings}, eng, kept


# 1. XN297 at 1 Mbit/s, scrambled, 5-byte address, hopping
w = dw.Xn297World(seed=5201, hop=4)
F, eng, kept = run(w)
ff, fr = F.get("fast_family", {}), F.get("fast_framing", {})
check(ff.get("label") == "MEASURED" and F["rate"]["value"]["rate"] == 1_000_000, "XN297 1 Mbit/s link: family and rate established through the preamble capture")
v = fr.get("value", {})
check(v.get("address") == w.truth["address"] and v.get("payload_bytes") == 10 and v.get("scrambled") is True and v.get("enhanced") is False,
      "XN297 framing decoded: address %s (truth %s), %s payload bytes" % (v.get("address"), w.truth["address"], v.get("payload_bytes")))
check(set(map(int, ff.get("value", {}).get("channels", {}))) <= set(w.truth["link_channels"]) | {w.truth["bind_channel"]},
      "frames reported only on channels the transmitter used: %s" % sorted(ff.get("value", {}).get("channels", {})))
check(kept, "the blind engine's findings are unchanged by the extra stages")
req = [a for a in eng.acq if a["question"].startswith("X1")]
check(req and all(a["reason"] for a in req), "each extra capture carries its reason (%d captures)" % len(req))

# 2. unscrambled, 3-byte address
w = dw.Xn297World(seed=5202, hop=2, scramble=False, addr_len=3, payload_len=7)
F, eng, kept = run(w)
v = F.get("fast_framing", {}).get("value", {})
cands = {c["address"]: c["bytes"] for c in v.get("address_candidates", [])}
check(cands.get(w.truth["address"]) == 3 and v.get("scrambled") is False and v.get("block_bytes") == 10 and len(cands) == 3,
      "XN297 not scrambled, 3-byte address: block decoded; the true address is among the %d candidate splits, none preferred as fact" % len(cands))

# 3. adversarial: the preamble followed by random bytes must not become an XN297 link
w = dw.Xn297World(seed=5203, hop=3, noise_only=True)
F, eng, kept = run(w)
check(F.get("fast_family", {}).get("label") == "UNRESOLVED" and "fast_framing" not in F and F.get("rate", {}).get("label", "UNRESOLVED") == "UNRESOLVED",
      "preamble + random bytes at 1 Mbit/s: no family, no rate asserted (%s)" % F.get("fast_family", {}).get("statement", "")[:90])

# 4. a 1 Mbit/s link that is not XN297 (8-bit preamble, 4-byte sync): abstain
F, eng, kept = run(dw.fast_world("f4", seed=5204))
check(F.get("fast_family", {}).get("label") == "UNRESOLVED" and "fast_framing" not in F, "1 Mbit/s non-XN297 link: abstains, says what is not excluded")

# 5. nRF24L01 missing: the stage is refused as an instrument limit, not reported as 'no XN297'
F, eng, kept = run(dw.Xn297World(seed=5205), present=("cc2500", "a7105", "cyrf6936"))
st = F.get("fast_family", {})
check(st.get("label") == "UNRESOLVED" and st["value"]["refused"] and not any(t["rate"] == 1_000_000 for t in st["value"]["tried"]),
      "no nRF24L01: the 1 Mbit/s captures are listed as refused (%d), not as empty" % len(st.get("value", {}).get("refused", [])))

# 6. A7105 second-chip check on a 250 kbit/s link the blind engine decoded
w = dw.DemoWorld(name="a6", seed=5206, hop=3)
F, eng, kept = run(w)
a = F.get("a7105_check", {})
check(a.get("label") == "MEASURED" and a["value"]["a7105"]["with_it"] >= 6, "A7105 check: %s" % a.get("statement", "")[:150])
acq = [x for x in eng.acq if x["question"].startswith("X2")]
check(bool(acq) and eng.inst.history[-1]["chip"] == "a7105", "the A7105 capture is an engine acquisition with its own record")
# 7. A7105 absent: neutral
F, eng, kept = run(dw.DemoWorld(name="a7", seed=5207, hop=3), present=("nrf24", "cc2500", "cyrf6936"))
a = F.get("a7105_check", {})
check(a.get("label") == "UNRESOLVED" and "rate" in F and F["rate"]["label"] != "UNRESOLVED" and kept, "A7105 absent: check unresolved, blind findings kept")
# 8. XN297 at 250 kbit/s: the blind engine finds the rate but no framing; the family stage decodes the frames
w = dw.Xn297World(name="x8", seed=5208, hop=3, rate=250_000, period_us=8000)
F, eng, kept = run(w)
v = F.get("fast_framing", {}).get("value", {})
check(F.get("rate", {}).get("value", {}).get("rate") == 250_000 and w.truth["address"] in [c["address"] for c in v.get("address_candidates", [])],
      "XN297 at 250 kbit/s: rate from the blind engine (%s), framing from the family stage (%s)" % (
          F.get("rate", {}).get("value", {}).get("method", "blind"), F.get("fast_framing", {}).get("label")))
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
