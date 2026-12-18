#!/usr/bin/env python3
"""Offline acquisition-to-discovery session over the stored hardware fixtures (no instrument attached).
  python3 host/run_offline_session.py OUT.json"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hdpipeline  # noqa: E402,F401
from hdpipeline import session  # noqa: E402

FIX = os.path.join(HERE, "..", "tests", "fixtures")
inst = [{"id": "zbdongle-p-01", "source": "manifest instruments/manifests/zbdongle-p-01.json (offline: no device attached)",
         "caps": json.load(open(os.path.join(HERE, "instruments", "caps", "mpmv2-bench-zbdongle-p.json")))}]
res, _, _ = session.run([os.path.join(FIX, "sonoff_f35_stock_bind_ch28_20261218"),
                         os.path.join(FIX, "sonoff_f35_stock_flight_ch27_20261218")], inst,
                        {"rx.xn297", "rx.raw", "survey.rssiscan"})
res["kind"] = "OFFLINE replay of HARDWARE captures (sanitized fixtures)"
json.dump(res, open(sys.argv[1], "w"), indent=1, default=lambda o: o.hex() if isinstance(o, bytes) else str(o))
print("stages:", {k: v["status"] for k, v in res["stages"].items()})
