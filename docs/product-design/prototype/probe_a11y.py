#!/usr/bin/env python3
"""Keyboard and accessible-name probe for the prototype (offline). Writes ../evaluation/a11y_probe.json."""
import json, os, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
H = Path(__file__).resolve().parent; URL = (H / "index.html").as_uri()
exe = os.environ.get("HDNG_CHROMIUM") or shutil.which("google-chrome") or shutil.which("chromium")
UNNAMED = """() => [...document.querySelectorAll('a,button,input,select,textarea,[tabindex]')].filter(e => e.offsetParent !== null)
  .filter(e => !((e.getAttribute('aria-label') || e.title || e.innerText || e.value || e.placeholder || (e.labels && e.labels[0] && e.labels[0].innerText) || '').trim()))
  .map(e => e.outerHTML.slice(0, 90))"""
res = {}
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=exe, args=["--no-sandbox"])
    for c in "abc":
        pg = b.new_page(viewport={"width": 1440, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        r = {}
        pg.goto(f"{URL}?concept={c}&preset=research#/overview"); pg.wait_for_timeout(200)
        order = []
        for _ in range(40):
            pg.keyboard.press("Tab")
            order.append(pg.evaluate("() => {const e=document.activeElement; return (e.id||e.className||e.tagName)+':'+(e.innerText||e.getAttribute('aria-label')||'').trim().slice(0,20)}"))
        r["tab_order_first_12"] = order[:12]
        r["focus_ring_visible"] = pg.evaluate("() => {const e=document.activeElement, s=getComputedStyle(e); return s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2}")
        pg.keyboard.press("Escape"); pg.click("body", position={"x": 700, "y": 500})
        pg.keyboard.press("Control+k"); pg.wait_for_timeout(100)
        r["ctrl_k_opens_palette"] = pg.evaluate("() => { const p=document.querySelector('.palette'); return !!p && getComputedStyle(p).display !== 'none' && !p.hidden }")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(50)
        pg.keyboard.press("g"); pg.keyboard.press("i"); pg.wait_for_timeout(150)
        r["g_i_goes_to_inventory"] = pg.evaluate("() => location.hash") == "#/inventory"
        pg.goto(f"{URL}?concept={c}&preset=research#/capture"); pg.wait_for_timeout(150)
        pg.click("#caprec"); pg.wait_for_timeout(80)
        r["record_opens_typed_auth_dialog"] = pg.evaluate("() => document.getElementById('dlg').open")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(80)
        r["escape_cancels_without_recording_tmp"] = pg.evaluate("() => !document.getElementById('dlg').open") and "Recording" not in pg.inner_text(".top")
        r["escape_cancels_without_recording"] = r.pop("escape_cancels_without_recording_tmp")
        pg.click("#caprec"); pg.fill("#typed", "I approve receive-only capture on INS-0001"); pg.click("#tok"); pg.wait_for_timeout(300)
        pg.focus("body"); pg.evaluate("() => document.activeElement.blur()")
        steps = 0
        for steps in range(1, 41):
            pg.keyboard.press("Tab")
            if pg.evaluate("() => document.activeElement.classList.contains('stopbtn')"): break
        else: steps = None
        r["tabs_to_reach_enabled_stop"] = steps
        pg.keyboard.press("Enter"); pg.wait_for_timeout(150)
        r["enter_on_stop_stops_run"] = "Recording" not in pg.inner_text(".top")
        unnamed = {}
        for v in ("overview", "inventory", "capture", "experiments", "evidence", "firmware", "assistant", "settings"):
            pg.goto(f"{URL}?concept={c}&preset=research#/{v}"); pg.wait_for_timeout(120); u = pg.evaluate(UNNAMED)
            if u: unnamed[v] = u
        r["unnamed_controls"] = unnamed; r["js_errors"] = errs
        res[c] = r; pg.close()
    b.close()
(H.parent / "evaluation" / "a11y_probe.json").write_text(json.dumps(res, indent=1))
for c, r in res.items(): print(c, {k: (v if not isinstance(v, (dict, list)) else len(v)) for k, v in r.items()})
