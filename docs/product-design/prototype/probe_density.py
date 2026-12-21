#!/usr/bin/env python3
"""Density probe: the current app (served locally from this checkout, empty temp root) vs prototype concepts, 1440x900.
Measures base font size, median table-row height, chrome height and top-level destinations reachable from the chrome.
Writes ../evaluation/density_probe.json."""
import json, os, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright
H = Path(__file__).resolve().parent; ROOT = H.parents[2]; URL = (H / "index.html").as_uri()
exe = os.environ.get("HDNG_CHROMIUM") or shutil.which("google-chrome") or shutil.which("chromium")
M = """() => {const rows=[...document.querySelectorAll('table tbody tr')].filter(r=>r.offsetParent).map(r=>r.getBoundingClientRect().height).sort((a,b)=>a-b);
 const navs=[...document.querySelectorAll('nav a, .nav a')].filter(a=>a.offsetParent);
 const main=document.querySelector('main,#view,.view'); const top=main?main.getBoundingClientRect().top:null;
 return {base_font_px:parseFloat(getComputedStyle(document.body).fontSize), median_row_px:rows.length?rows[rows.length>>1]:null, rows:rows.length,
  chrome_top_px:top, nav_destinations:new Set(navs.map(a=>a.getAttribute('href'))).size}}"""
s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
res = {}
with tempfile.TemporaryDirectory() as d:
    p = subprocess.Popen([sys.executable, str(ROOT / "hopdiag-ng/app/hdng_app.py"), "--root", d, "--http-port", str(port), "--no-browser"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(executable_path=exe, args=["--no-sandbox"]); pg = b.new_page(viewport={"width": 1440, "height": 900})
            for _ in range(50):
                try: pg.goto(f"http://127.0.0.1:{port}/#/caps"); break
                except Exception: time.sleep(.2)
            pg.wait_for_timeout(1200); res["current_app_caps"] = pg.evaluate(M)
            pg.goto(f"http://127.0.0.1:{port}/#/hw"); pg.wait_for_timeout(1000); res["current_app_hw"] = pg.evaluate(M)
            for c in "abc":
                for v in ("inventory", "firmware"):
                    pg.goto(f"{URL}?concept={c}&preset=research#/{v}"); pg.wait_for_timeout(200); res[f"concept_{c}_{v}"] = pg.evaluate(M)
            b.close()
    finally: p.terminate()
(H.parent / "evaluation" / "density_probe.json").write_text(json.dumps(res, indent=1))
for k, v in res.items(): print(k, v)
