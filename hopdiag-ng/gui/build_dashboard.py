#!/usr/bin/env python3
"""Embed an AUTO report and a discovery session into the dashboard page (one self-contained HTML file).
  build_dashboard.py OUT.html [--auto REPORT.json] [--session SESSION.json] [--banner sim|hw|mixed]"""
import argparse
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("--auto"); ap.add_argument("--session"); ap.add_argument("--banner", default="mixed")
a = ap.parse_args()
B = {"sim": '<span class="banner sim">SIMULATION</span>', "hw": '<span class="banner hw">HARDWARE CAPTURES</span>',
     "mixed": '<span class="banner sim">AUTO tab: SIMULATION</span> <span class="banner hw">Guided/Session tabs: HARDWARE captures (offline)</span>'}
data = {"generated": "generated " + time.strftime("%Y-%m-%d %H:%M"), "banner": B[a.banner],
        "auto": json.load(open(a.auto)) if a.auto else None, "session": json.load(open(a.session)) if a.session else None}
html = open(os.path.join(HERE, "template.html")).read().replace("/*DATA*/null", json.dumps(data, default=str).replace("</", "<\\/"))
open(a.out, "w").write(html)
print(a.out, len(html))
