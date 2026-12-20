#!/usr/bin/env python3
"""Drives the recorder page in a real (headless) browser against an application in --contributor-simulator mode, as a
contributor would: ticks the boxes, starts, presses the first offered button whenever the page waits (Done / Record /
Record this / Record again), lets the countdowns and NOW prompts run by themselves, saves the contribution file.
Screenshots go to OUT_DIR.

  python3 tools/test_recorder_browser.py APP_DIR OUT_DIR"""
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright

app_dir, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
with socket.socket() as s_:
    s_.bind(("127.0.0.1", 0))
    port = s_.getsockname()[1]
p = subprocess.Popen([sys.executable, os.path.join(app_dir, "app", "hdng_app.py"), "--contributor-simulator", "--no-browser",
                      "--http-port", str(port), "--root", tempfile.mkdtemp()], cwd=app_dir, env=dict(os.environ, PYTHONHASHSEED="0"))
fails = 0
try:
    for _ in range(100):
        try:
            urllib.request.urlopen("http://127.0.0.1:%d/" % port)
            break
        except OSError:
            time.sleep(0.2)
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 900, "height": 1000}, accept_downloads=True)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://127.0.0.1:%d/" % port)
        pg.wait_for_selector("#step-final")
        pg.screenshot(path=os.path.join(out, "01-start.png"), full_page=True)
        pg.check("#c-props")
        pg.click("#b-sim")
        t0, shots, clicked = time.time(), set(), []
        while time.time() - t0 < 2400:
            txt = pg.inner_text("#now-text")
            if "Finished." in txt or "Stopped." in txt or "error" in txt:
                break
            btns = pg.query_selector_all("#now-buttons button")
            label = btns[0].inner_text() if btns else ""
            for key, pat in (("02-confirm", r"^Done$"), ("03-ready", r"^Record \(starts"), ("04-offer", r"^Record this$")):
                if key not in shots and re.match(pat, label):
                    shots.add(key)
                    pg.screenshot(path=os.path.join(out, key + ".png"))
            if pg.inner_text("#now-live").startswith("Recording") and "05-recording" not in shots:
                shots.add("05-recording")
                pg.screenshot(path=os.path.join(out, "05-recording.png"))
            if btns and not label.startswith("Record (starts"):
                clicked.append(label)
                btns[0].click()
                time.sleep(0.4)
            time.sleep(0.25)
        pg.screenshot(path=os.path.join(out, "06-finished.png"), full_page=True)
        print("final:", pg.inner_text("#now-text"))
        print("clicked:", {k: clicked.count(k) for k in set(clicked)})
        with pg.expect_download() as dl:
            pg.click("#b-save")
        f = dl.value
        dest = os.path.join(out, f.suggested_filename)
        f.save_as(dest)
        print("saved:", os.path.basename(dest), os.path.getsize(dest))
        pg.screenshot(path=os.path.join(out, "07-saved.png"))
        print("page errors:", errors)
        fails += bool(errors) + ("All required steps are recorded" not in pg.inner_text("#now-text"))
        b.close()
finally:
    p.terminate()
    p.wait(10)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
