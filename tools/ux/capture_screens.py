#!/usr/bin/env python3
"""Walk every major screen of the real local app in headless Chromium and save screenshots.

Used for the UX audit (before) and visual regression (after). Hardware-free: it only creates a
Collection, runs the built-in simulated transmitter and the simulated control experiment, and
imports a preserved R2 fixture. No serial port is opened.

usage: python3 tools/ux/capture_screens.py OUTDIR [--sizes 1366x768,1920x1080] [--schemes light,dark]
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from test_gui_browser import chromium_path  # noqa: E402


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_up(page, url):
    for _ in range(60):
        try:
            page.goto(url, timeout=1500)
            return
        except Exception:
            time.sleep(.15)
    raise RuntimeError("app did not start")


def seed(page, base, guided):
    """one Collection; with guided=True it declares stick controls and a Mode 2 Q X7 so control prompts are drawn"""
    page.goto(base)
    if not guided:
        page.locator("#nn").fill("P51 bench investigation")
        page.locator("#newc button").click()
        page.wait_for_url("**/#/c/*")
        return page.url.rsplit("/", 1)[-1]
    c = page.evaluate("""fetch('/api/collections',{method:'POST',headers:{'X-HDNG-Token':TOKEN,'Content-Type':'application/json'},
      body:JSON.stringify({name:'P51 bench investigation',description:'4-channel stock transmitter',
      controls:[['throttle','oneway'],['aileron','centred'],['elevator','centred']]})}).then(r=>r.json())""")
    page.evaluate("cid=>localStorage.setItem('upl-tx-'+cid,JSON.stringify({profile:'frsky-qx7',mode:2,module:'iRangeX IRX4 Plus (MULTI)',custom:{}}))", c["id"])
    page.goto(base + "#/c/" + c["id"])
    page.wait_for_selector("#setup")
    return c["id"]


def shoot(page, out, name, full=True):
    page.wait_for_timeout(350)
    p = out / f"{name}.png"
    page.screenshot(path=str(p), full_page=full)
    return p.name


def walk(page, base, out, tag, cid, extra):
    shots = []
    def s(name, full=True):
        shots.append(shoot(page, out, f"{tag}-{name}", full))
    page.goto(base + "#/")
    page.wait_for_selector("h2")
    s("01-home")
    page.goto(base + f"#/c/{cid}")
    page.wait_for_selector("#setup")
    s("02-collection")
    page.goto(base + "#/caps")
    page.wait_for_selector("h2")
    s("03-capabilities")
    page.goto(base + "#/hw")
    page.wait_for_selector("#hwgo")
    s("04-hardware-check")
    page.goto(base + "#/experiment/p51-a1-to-control-transition-v1")
    page.wait_for_selector("#exstart")
    s("05-guided-experiment")
    page.goto(base + "p51")
    page.wait_for_selector("#steps article", timeout=8000)
    s("06-p51-workflow")
    if page.evaluate("typeof UPL!=='undefined'"):
        page.goto(base + "guide")
        page.wait_for_selector("#dsbody .act")
        s("08-practice-and-components")
    for name, url in extra:
        page.goto(base + url)
        page.wait_for_timeout(800)
        s(name)
    return shots


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--sizes", default="1366x768,1920x1080")
    ap.add_argument("--schemes", default="light,dark")
    ap.add_argument("--app-root", default=str(ROOT))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    port = free_port()
    manifest = {"app_root": a.app_root, "shots": []}
    with tempfile.TemporaryDirectory() as d:
        proc = subprocess.Popen([sys.executable, str(Path(a.app_root) / "hopdiag-ng/app/hdng_app.py"), "--root", d,
                                 "--http-port", str(port), "--no-browser"], env=dict(os.environ, PYTHONHASHSEED="0"),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{port}/"
        try:
            with sync_playwright() as pw:
                br = pw.chromium.launch(executable_path=chromium_path(), headless=True, args=["--no-sandbox"])
                page = br.new_page(viewport={"width": 1366, "height": 768})
                wait_up(page, base)
                shoot(page, out, "00-first-run-empty", full=False)
                guided = page.evaluate("typeof UPL!=='undefined'")
                cid = seed(page, base, guided)
                # finished simulated session for the results screen
                page.goto(base + f"#/c/{cid}")
                page.locator("#news").click()
                page.wait_for_timeout(500)
                shoot(page, out, "00-new-session-wizard")
                extra = []
                try:
                    page.locator("input[name=mode][value=sim]").check()
                    shoot(page, out, "00-new-session-wizard-sim")
                    page.get_by_role("button", name="Start session").click(timeout=3000)
                    page.wait_for_selector("#rv h2, #rvhead h2", timeout=8000)
                    page.wait_for_timeout(1200)
                    shoot(page, out, "00-running-session")
                    prompted = False
                    for _ in range(40):              # wait until the session has actually started
                        if page.evaluate("fetch('/api/state',{headers:{'X-HDNG-Token':TOKEN}}).then(r=>r.json())").get("running"):
                            break
                        time.sleep(.25)
                    for _ in range(240):
                        if page.locator("#pd").count():
                            txt = page.locator("#pbox").inner_text() if page.locator("#pbox").count() else ""
                            if not prompted:
                                shoot(page, out, "00-operator-prompt")
                                prompted = True
                            if guided and ("AILERON" in txt or "ELEVATOR" in txt or "THROTTLE" in txt) and not manifest.get("stick_shot"):
                                page.wait_for_timeout(2200)
                                shoot(page, out, "00-operator-prompt-stick")
                                page.locator("#fm").click()
                                page.wait_for_timeout(1500)
                                shoot(page, out, "00-focus-mode", full=False)
                                page.keyboard.press("Escape")
                                manifest["stick_shot"] = txt[:200]
                            page.wait_for_timeout(650)
                            page.locator("#pd").click()
                            page.wait_for_timeout(400)
                            continue
                        st = page.evaluate("fetch('/api/state',{headers:{'X-HDNG-Token':TOKEN}}).then(r=>r.json())")
                        if not st.get("running"):
                            break
                        time.sleep(.5)
                    shoot(page, out, "00-session-finished")
                    page.goto(base + f"#/c/{cid}")
                    page.wait_for_timeout(800)
                    link = page.locator("#main table a").first
                    if link.count():
                        extra.append(("07-session-results", link.get_attribute("href")))
                except Exception as e:  # the wizard is documented in the audit even if this path changes
                    manifest["wizard_note"] = str(e)
                br.close()
                for scheme in a.schemes.split(","):
                    for size in a.sizes.split(","):
                        w, h = map(int, size.split("x"))
                        br = pw.chromium.launch(executable_path=chromium_path(), headless=True, args=["--no-sandbox"])
                        ctx = br.new_context(viewport={"width": w, "height": h}, color_scheme=scheme)
                        page = ctx.new_page()
                        manifest["shots"] += walk(page, base, out, f"{scheme}-{size}", cid, extra)
                        br.close()
        finally:
            proc.terminate()
            proc.wait(10)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print("saved", len(manifest["shots"]) + 3, "screenshots to", out)


if __name__ == "__main__":
    main()
