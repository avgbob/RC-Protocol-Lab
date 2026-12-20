#!/usr/bin/env python3
"""P1-3: one operation-level capability source (host/instruments/caps3.py) in the proposed hdng-instrument-caps/3 shape,
read by the application, the follow-up planner and the hypothesis layer."""
import json
import os
import sys

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(H, "..", ".."))
sys.path[:0] = [os.path.join(R, "host", "instruments"), os.path.join(R, "host", "hdcoll"), os.path.join(R, "app")]
import caps3  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


try:
    import jsonschema  # noqa: E402
    sch = json.load(open(os.path.join(R, "docs", "contract", "proposed_grok_f642a18", "hdng-instrument-contract-v3.schema.json"), encoding="utf-8"))
    desc = dict(sch["$defs"]["InstrumentCapabilityDescriptor"], **{"$defs": sch["$defs"]})
    for m in ("irx4", "sim", "mpmv2", "replay", "import"):
        errs = [e.message for e in jsonschema.Draft202012Validator(desc).iter_errors(caps3.descriptor(m))]
        check(not errs, "%s descriptor validates against Grok's proposed v3 schema %s" % (m, errs[:2]))
except ImportError:
    print("SKIP schema validation: jsonschema not installed")
for m in ("irx4", "sim", "mpmv2"):
    d = caps3.descriptor(m)
    check(d["tx_policy"] == "never" and all(o["validation_level"] != "hardware-validated" for o in d["operations"]),
          "%s: never transmits; no operation claims hardware validation in this application" % m)
check(caps3.can_receive("mpmv2", 2_000_000) and not caps3.can_receive("mpmv2", 125_000) and caps3.max_capture_bytes("mpmv2", 250_000) == 1400,
      "MPM-v2: presets 250k/1M/2M, 1400-byte captures (the bench path), 125 kbit/s not declared")
check(caps3.can_receive("irx4", 125_000) and caps3.max_capture_bytes("irx4", 250_000) == 61 and caps3.max_capture_bytes("irx4", 2_000_000) == 32
      and caps3.has("irx4", "rx.raw"), "IRX4: CC2500 1.2-500 kbit/s 61 bytes, nRF24 2 Mbit/s 32 bytes")
check(not caps3.descriptor("replay")["operations"], "a recorded corpus has no live operations")
import followup  # noqa: E402
import derive  # noqa: E402
check(followup.caps3 is caps3 and derive._C3 is caps3, "the follow-up planner and the hypothesis feasibility read the same module")
check(caps3.rates_text("mpmv2") in derive.FEASIBLE["mpmv2"][1]["bitrate"], "hypothesis feasibility text comes from the descriptor")
import hdng_app  # noqa: E402
inst = hdng_app.instruments()
check(inst["capabilities"]["mpmv2"] == caps3.descriptor("mpmv2") and inst["capabilities"]["irx4"] == caps3.descriptor("irx4"),
      "the application shows the same descriptors")
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
