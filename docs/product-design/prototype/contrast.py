#!/usr/bin/env python3
"""WCAG 2.x contrast for each concept x theme token pair in concepts.css. Writes evaluation/contrast.json; prints failures."""
import re, json, sys
from pathlib import Path
H = Path(__file__).resolve().parent
css = (H / "concepts.css").read_text()
def lum(h):
    h = h.lstrip("#"); h = h * 2 if len(h) == 3 else h; c = [int(h[i:i+2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
def cr(a, b): la, lb = sorted((lum(a), lum(b)), reverse=True); return round((la + .05) / (lb + .05), 2)
PAIRS = [("ink", "bg", 4.5), ("ink", "panel", 4.5), ("ink-2", "panel", 4.5), ("ink-3", "panel", 3.0), ("chrome-ink", "chrome", 4.5),
         ("chrome-ink-2", "chrome", 4.5), ("accent-ink", "accent", 4.5), ("accent", "panel", 3.0), ("ok", "ok-bg", 4.5), ("warn", "warn-bg", 4.5),
         ("bad", "bad-bg", 4.5), ("info", "info-bg", 4.5), ("sim", "sim-bg", 4.5), ("rf", "rf-bg", 4.5), ("stop", "panel", 3.0), ("focus", "panel", 3.0)]
out, fails = {}, []
for m in re.finditer(r"body\[data-concept=(\w)\]\[data-theme=(\w+)\]\{([^}]*)\}", css):
    c, t, body = m.groups(); v = dict(re.findall(r"--([\w-]+):(#[0-9a-fA-F]{6}|#fff\b)", body)); k = f"{c}-{t}"; out[k] = {}
    for fg, bg, need in PAIRS:
        r = cr(v[fg], v[bg]); out[k][f"{fg}/{bg}"] = r
        if r < need: fails.append(f"{k} {fg}/{bg} {r} < {need}")
    out[k]["white/stop"] = cr("#ffffff", v["stop"])
    if out[k]["white/stop"] < 4.5: fails.append(f"{k} white/stop {out[k]['white/stop']}")
(H.parent / "evaluation" / "contrast.json").write_text(json.dumps(out, indent=1))
print("\n".join(fails) or "all pairs pass"); print(len(out), "concept/theme combinations")
