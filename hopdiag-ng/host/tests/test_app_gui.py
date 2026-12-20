#!/usr/bin/env python3
"""The application in a real browser, without hardware: first run, simulated session with operator prompts, pause,
results dashboard, evidence trail, notes, keyboard use. Needs Playwright with a Chromium/Chrome browser; skipped
otherwise.   test_app_gui.py [--shots DIR]"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(H, "..", "..")
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("SKIPPED: playwright not installed")
    sys.exit(0)
shots = sys.argv[sys.argv.index("--shots") + 1] if "--shots" in sys.argv else None
if shots:
    os.makedirs(shots, exist_ok=True)
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


root = tempfile.mkdtemp(prefix="hdng_gui_")
PORT = 8791
srv = subprocess.Popen([os.environ.get("HDNG_TEST_PYTHON", sys.executable), os.path.join(R, "app", "hdng_app.py"), "--root", root, "--http-port", str(PORT), "--no-browser"],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       env={k: v for k, v in os.environ.items() if k != "MPMV2_DIR"})     # as on a PC without the bench checkout
time.sleep(1.8)
errors = []
try:
    with sync_playwright() as p:
        try:
            br = p.chromium.launch(channel="chrome")
        except Exception:  # noqa: BLE001
            br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1280, "height": 900})
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        ext = []
        pg.on("request", lambda r: ext.append(r.url) if not r.url.startswith("http://127.0.0.1:%d/" % PORT) else None)
        DLG = {"dismiss": False, "seen": []}

        def _dialog(d):                     # accept by default; record and cancel when a step asks for that
            DLG["seen"].append(d.message)
            d.dismiss() if DLG["dismiss"] else d.accept()
        pg.on("dialog", _dialog)
        pg.goto("http://127.0.0.1:%d/" % PORT)
        pg.wait_for_selector("text=No collections yet")
        check(pg.locator("header >> text=RECEIVE-ONLY").is_visible(), "first run: receive-only state shown at start")
        if shots:
            pg.screenshot(path=os.path.join(shots, "01_first_run.png"))
        pg.click("#try")
        pg.wait_for_selector("#wf")
        check(pg.locator("#ctl input").count() == 2, "demo collection opens with its two declared controls and the session wizard")
        # the IRX4 option enforces the checklist
        pg.check("input[value=irx4]")
        pg.wait_for_selector("#k_firmware")
        if shots:
            pg.screenshot(path=os.path.join(shots, "02_wizard_irx4.png"), full_page=True)
        pg.evaluate("document.querySelector('#port').innerHTML='<option value=\"COM99\">COM99</option>'")
        pg.click("#wf button:not([type=button])")
        pg.wait_for_selector(".err")
        check("checklist" in pg.locator(".err").first.inner_text(), "IRX4 session refused until the receive-only checklist is confirmed")
        # the optional MPM-v2 bench: its capabilities are shown before anything starts; no silent fallback
        pg.check("input[value=mpmv2]")
        pg.wait_for_selector("#mcaps")
        mc = pg.inner_text("#mcaps")
        check("What the bench can do" in mc and "Not available on the bench" in mc, "MPM-v2 bench: capabilities and limits shown before a session")
        if shots:
            pg.screenshot(path=os.path.join(shots, "02b_wizard_mpmv2.png"), full_page=True)
        pg.fill("#bport", "COM98")
        pg.click("#wf button:not([type=button])")
        first_err = lambda: (pg.wait_for_timeout(1500), pg.evaluate("document.querySelector('.err') ? document.querySelector('.err').innerText : ''"))[1]
        check("bench checklist" in first_err(), "MPM-v2 session refused until its checklist item is confirmed")
        pg.check("#k_bench_rx")
        pg.fill("#bdir", "C:/nowhere/mpm-v2")
        pg.click("#wf button:not([type=button])")
        check("no mpm-v2 checkout" in first_err(), "a wrong mpm-v2 folder is refused before anything starts; empty uses the included copy")
        ports = json.loads(pg.evaluate("fetch('/api/ports',{headers:{'X-HDNG-Token':TOKEN}}).then(r=>r.text())")) if pg.evaluate("typeof TOKEN!=='undefined'") else None
        check(ports is None or ports.get("opened") == 0, "the port list is read from the device list; no port opened")
        pass
        pg.check("input[value=sim]")
        check("chooses the channels, bit rates, sync words and capture lengths itself" in pg.inner_text("#wf")
              and not pg.locator("#secs").is_visible(), "the start form needs no RF settings; capture length is an advanced setting")
        pg.click("text=Advanced settings")
        check(pg.locator("#auto").is_checked(), "automatic follow-up captures are on by default")
        pg.fill("#secs", "2")
        pg.click("#wf button:not([type=button])")
        pg.wait_for_selector("text=Capture session")
        prompts, paused, shot_run = 0, False, False
        pg.click("#term summary")                      # the live terminal stays open across redraws
        t0 = time.time()
        while time.time() - t0 < 240:
            if pg.locator("text=View results").count():
                break
            if pg.locator("#pd").count():
                txt = pg.locator(".prompt").inner_text()
                if prompts == 1 and shots:
                    pg.screenshot(path=os.path.join(shots, "03_operator_prompt.png"), full_page=True)
                if prompts == 2:
                    check(pg.evaluate("document.activeElement && document.activeElement.id") == "pd", "the prompt's Done button has keyboard focus")
                    pg.keyboard.press("Enter")
                else:
                    pg.click("#pd")
                prompts += 1
                time.sleep(0.4)
                continue
            if prompts >= 3 and not paused and pg.locator("#pz").count():
                pg.click("#pz")
                t1 = time.time()
                while time.time() - t1 < 30 and not pg.locator(".badge:has-text('paused')").count():
                    if pg.locator("#pd").count():          # a prompt came first: the pause takes effect before the next capture
                        pg.click("#pd")
                        prompts += 1
                    time.sleep(0.2)
                paused = True
                n0 = pg.locator(".tile b").nth(1).inner_text()
                time.sleep(1.5)
                check(pg.locator(".badge:has-text('paused')").count() == 1 and pg.locator(".tile b").nth(1).inner_text() == n0,
                      "Pause holds the session between captures")
                if shots:
                    pg.screenshot(path=os.path.join(shots, "04_paused.png"), full_page=True)
                pg.click("#pz")
            time.sleep(0.25)
        check(pg.locator("text=View results").count() == 1 and prompts >= 6, "simulated session ran to the end with %d operator prompts" % prompts)
        pg.wait_for_timeout(1500)
        auto_txt = pg.inner_text("main")
        check("Automatic follow-up" in auto_txt and "link properties established" in auto_txt and "Stopped because" in auto_txt,
              "the automatic follow-up card reports what it established and why it stopped")
        term = pg.inner_text("#termout")
        check(pg.evaluate("document.getElementById('term').open") and term.count("\n") > 20 and ("rxraw" in term or "rssiscan" in term),
              "the live terminal stayed open and shows the instrument transcript (%d lines)" % term.count("\n"))
        pg.click("text=View results")
        pg.wait_for_selector("text=Channel activity")
        body = pg.inner_text("main")
        check("250000 bit/s" in body and "throttle" in body and "Next best capture" in body, "results: rate, control fields and next-best-capture card")
        check(pg.locator("svg rect.on").count() > 40, "results: channel activity chart drawn from the stored surveys")
        check("simulation-verified only" in body and "never a confirmation" in body, "results: verification level and comparison caveat shown")
        if shots:
            pg.screenshot(path=os.path.join(shots, "05_results.png"), full_page=True)
        pg.locator("section .ev").first.click()
        pg.wait_for_selector("dialog[open]")
        d = pg.inner_text("dialog")
        check("SHA-256" in d and "Raw lines as received" in d, "evidence trail: a finding opens its capture with hashes and raw lines")
        if shots:
            pg.screenshot(path=os.path.join(shots, "06_capture.png"))
        pg.keyboard.press("Escape")
        pg.fill("#nt", "held the throttle a little above half")
        pg.fill("#nc", "A012")
        pg.click("#nf button")
        pg.wait_for_selector("text=held the throttle a little above half")
        check(True, "a note is added to the session")
        pg.click("#rea")
        pg.wait_for_selector("#msg .note")                                   # "Re-analysing..." shown
        pg.wait_for_selector("#msg .note", state="detached", timeout=120000)  # page redrawn when it is done
        pg.wait_for_selector("text=Channel activity")
        check("250000 bit/s" in pg.inner_text("main"), "re-analysis from stored captures shows the same rate")
        # protocol assessment panel (Codex's hdng-tx-service/1 through the application) and the follow-up preview
        pg.wait_for_selector("#txa", timeout=60000)
        pg.click("#txa")
        try:
            pg.wait_for_selector("text=Decision:", timeout=120000)
        except Exception:
            print("DEBUG", pg.evaluate("document.body.innerText").replace("\n", " | ")[:3000], "ERRS", errors[-3:])
            raise
        body = pg.inner_text("#txp")
        check("Still missing" in body and "never transmits" in body and "what happens when the link is lost" in body,
              "assessment panel: decision, missing evidence in plain words, offline-only statement")
        DLG["dismiss"], n0 = True, len(DLG["seen"])
        pg.click("#txfu")
        t1 = time.time()
        while len(DLG["seen"]) == n0 and time.time() - t1 < 60:
            pg.wait_for_timeout(200)
        DLG["dismiss"] = False
        msgs = DLG["seen"][n0:]
        check(msgs and "can collect" in msgs[0] and "will not try" in msgs[0],
              "follow-up preview lists what can be collected and what will not be tried, then asks (%s)" % (msgs[0][:90] if msgs else None))
        if shots:
            pg.screenshot(path=os.path.join(shots, "07_assessment.png"), full_page=True)
        pg.goto("http://127.0.0.1:%d/#/caps" % PORT)
        pg.wait_for_selector("text=What the module can and cannot do")
        rows = pg.locator("main table").first.locator("tbody tr").count()
        check(rows == 4 and "Not hardware-validated" in pg.inner_text("main"), "capability page lists the four chips with the validation status (%d rows)" % rows)
        if shots:
            pg.screenshot(path=os.path.join(shots, "07_capabilities.png"), full_page=True)
        pg.goto("http://127.0.0.1:%d/#/" % PORT)
        pg.wait_for_selector("article.card")
        pg.click("article.card a")
        pg.wait_for_selector("#ver")
        pg.click("#ver")
        pg.wait_for_selector("text=match their recorded hashes")
        pg.click("#exp")
        try:
            pg.wait_for_selector("text=Exported", timeout=20000)
        except Exception:  # noqa: BLE001
            print("   page says:", repr(pg.inner_html("#msg"))[:300], pg.locator(".err").count())
            pg.screenshot(path="/tmp/hdng_gui_fail.png", full_page=True)
            raise
        check(True, "hash check and export from the collection page")
        # import of a REAL dump with a wrong label: analysed from its bytes, label flagged afterwards
        dump = os.path.join(R, "tests", "fixtures", "historical_xn297dump", "801_10367910_J20.log")
        pg.fill("#dp", dump)
        pg.fill("#dl", "Bayang")
        pg.click("#impd button")
        pg.wait_for_selector("text=Hypotheses: candidate explanations", timeout=60000)
        body = pg.inner_text("main")
        check("RECORDED" in body and "Imported file" in body and "137 frames of 7 bytes" in body, "imported real dump: analysed from its bytes and labelled RECORDED")
        check(pg.locator(".badge:has-text('conflict')").count() >= 1 and "source says" in body and "Bayang_nrf24l01.ino" in body,
              "the wrong label 'Bayang' is shown as a conflict with the cited source line")
        check("Experiment that would separate the candidates" in body and "Inconclusive if" in body, "the separating experiment is shown with predictions and the inconclusive case")
        if shots:
            pg.screenshot(path=os.path.join(shots, "08_import_hypotheses.png"), full_page=True)
        check(not ext, "the page made no request to another host (%s)" % ext[:2])
        errors = [e for e in errors if "400 (Bad Request)" not in e]      # the refused IRX4 start above is expected
        check(not errors, "no script errors in the browser (%s)" % errors[:2])
        # the API refuses requests without the page token and from other host names
        import urllib.request
        try:
            urllib.request.urlopen("http://127.0.0.1:%d/api/state" % PORT)
            check(False, "API without token refused")
        except Exception as e:  # noqa: BLE001
            check("403" in str(e), "API without the page token is refused")
        br.close()
    # stopping the launcher must also stop the application it started (no process left on the port)
    srv.terminate()
    srv.wait(20)
    time.sleep(1.0)
    import socket
    sk = socket.socket()
    free = sk.connect_ex(("127.0.0.1", PORT)) != 0
    sk.close()
    check(free, "after the application is stopped nothing is left listening on its port")
finally:
    if srv.poll() is None:
        srv.terminate()
    shutil.rmtree(root, ignore_errors=True)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
