#!/usr/bin/env python3
"""Workflow tests for the operator-guidance UI against the real local app (headless Chromium, no hardware).

Covers: practice isolation (no API request at all), stick-mode mapping in the rendered UI, unknown-mode refusal,
reduced motion, keyboard operation of focus mode, a simulated capture session driven from focus mode (Done, Stop),
the requested-not-measured caption, desktop resolutions without horizontal overflow, the P51 page's structured steps
and stop bar, and audio settings/cue logging. Usage: python3 tools/ux/test_ux_workflows.py
"""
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

RESULTS = []


def check(cond, msg):
    RESULTS.append((bool(cond), msg))
    print(("PASS " if cond else "FAIL ") + msg, flush=True)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def api(page, path, body=None):
    js = """([p,b])=>fetch('/api/'+p,{method:b?'POST':'GET',headers:{'X-HDNG-Token':TOKEN,'Content-Type':'application/json'},
            body:b?JSON.stringify(b):undefined}).then(r=>r.json())"""
    return page.evaluate(js, [path, body])


def poll(page, fn, arg=None, timeout=10):
    """wait until a page function returns truthy (wait_for_function needs eval, which the app's CSP forbids)"""
    t0 = time.time()
    while time.time() - t0 < timeout:
        if page.evaluate(fn, arg):
            return True
        time.sleep(.1)
    raise TimeoutError(fn)


def no_overflow(page):
    return page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")


def main():
    port = free_port()
    base = f"http://127.0.0.1:{port}/"
    with tempfile.TemporaryDirectory() as d:
        proc = subprocess.Popen([sys.executable, str(ROOT / "hopdiag-ng/app/hdng_app.py"), "--root", d, "--http-port", str(port),
                                 "--no-browser"], env=dict(os.environ, PYTHONHASHSEED="0"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            with sync_playwright() as pw:
                br = pw.chromium.launch(executable_path=chromium_path(), headless=True, args=["--no-sandbox"])
                ctx = br.new_context(viewport={"width": 1366, "height": 768})
                page = ctx.new_page()
                for _ in range(60):
                    try:
                        page.goto(base + "guide", timeout=1500)
                        break
                    except Exception:
                        time.sleep(.15)

                # ---------------------------------------------------------------- practice isolation
                reqs = []
                page.on("request", lambda r: reqs.append(r.url))
                page.goto(base + "guide")
                page.wait_for_selector("#dsbody .act")
                check(page.locator(".practice-banner").first.is_visible(), "practice page shows the PRACTICE banner")
                check("Direction not shown" in page.locator("#dsbody").inner_text(), "stick mode not set: directional graphics are withheld")
                # Mode 1 vs Mode 2 through the real settings form
                for mode, ele_stick in ((1, "Left"), (2, "Right")):
                    page.locator(f"#txset input[name=mode][value='{mode}']").check()
                    page.locator("#txset button").click()
                    page.wait_for_timeout(200)
                    txt = page.locator("#dsbody").inner_text()
                    check("Right stick — horizontal axis — full RIGHT." in txt, f"mode {mode}: aileron right is the right stick, horizontal")
                    check(f"{ele_stick} stick — vertical axis — full FORWARD" in txt, f"mode {mode}: elevator forward is the {ele_stick.lower()} stick")
                    check(("Left" if mode == 2 else "Right") + " stick — vertical axis — HALF" in txt, f"mode {mode}: throttle on the correct stick")
                check("REQUESTED POSITION — not measured" in page.locator("#dsbody").inner_text() or
                      page.locator("#dsbody svg text", has_text="REQUESTED POSITION").count() > 0, "graphic captioned requested, not measured")
                body = page.locator("body").inner_text().lower()
                check("detected" not in body and "movement observed" not in body, "no claim of detected or observed movement")
                # keyboard: open practice focus mode with Enter, leave with Escape, focus returns
                page.locator("#seq").select_option("sticks")
                page.locator("#start").focus()
                page.keyboard.press("Enter")
                page.wait_for_selector(".focus:not([hidden])")
                check(page.locator(".focus .practice-banner").is_visible(), "focus mode in practice carries the PRACTICE banner")
                check("GET READY" in page.locator(".focus-head").inner_text(), "practice starts in Prepare")
                poll(page, "()=>document.querySelector('.focus-head') && !document.querySelector('.focus-head').textContent.startsWith('GET READY')", timeout=6)
                check(page.locator(".phases li.cur").inner_text().strip().endswith("Move now · Hold"), "after the prepare time the phase is Move now")
                box = page.locator(".focus [data-done]").bounding_box()
                check(box and box["height"] >= 63, "bench Done button is at least 64 px tall (%s)" % (box and box["height"]))
                page.wait_for_timeout(700)
                page.locator(".focus [data-done]").click()
                page.wait_for_timeout(300)
                check(page.locator(".focus-head").inner_text().startswith("HOLD"), "Done advances practice to Hold")
                page.locator(".focus [data-stop]").click()
                page.wait_for_timeout(200)
                check("COMPLETE" in page.locator(".focus-head").inner_text() or "STOPPED" in page.locator(".focus-head").inner_text(), "abort ends practice")
                page.keyboard.press("Escape")
                check(page.locator(".focus").get_attribute("hidden") is not None, "Escape leaves focus mode")
                check(page.evaluate("document.activeElement && document.activeElement.id") == "start", "focus returns to the button that opened focus mode")
                # audio settings and cue log
                page.locator("[data-a=enabled]").check()
                check(page.evaluate("JSON.parse(localStorage.getItem('upl-audio')).enabled === true"), "audio setting persists")
                page.locator("[data-preview=now]").click()
                rec = page.evaluate("UPL.guide.LOG.filter(r=>r.event==='cue_now').slice(-1)[0]")
                check(rec and rec["audio"] == "requested" and "t_ui_ms" in rec, "audio preview is logged with a UI-clock time")
                check("not synchronised" in page.evaluate("UPL.guide.CLOCK_NOTE"), "cue log states its clock is not synchronised")
                page.locator("[data-a=enabled]").uncheck()
                bad = [u for u in reqs if "/api/" in u or not (u.startswith(base + "guide") or u.startswith(base + "ux/"))]
                check(not bad, "practice made no API or other request (%d requests, offending %s)" % (len(reqs), bad[:3]))

                # ---------------------------------------------------------------- reduced motion
                rm = br.new_context(viewport={"width": 1366, "height": 768}, reduced_motion="reduce").new_page()
                rm.goto(base + "guide")
                rm.evaluate("localStorage.setItem('upl-tx-practice',JSON.stringify({profile:'frsky-qx7',mode:2,custom:{}}))")
                rm.reload()
                rm.locator("#startinline").click()
                k = rm.locator("#inline [data-knob=right]")
                a = (k.get_attribute("cx"), k.get_attribute("cy"))
                rm.wait_for_timeout(1200)
                b = (k.get_attribute("cx"), k.get_attribute("cy"))
                check(a == b and rm.locator("#inline .tx-arrow").count() >= 1, "reduced motion: static knob at target with the arrow shown")
                rm.close()

                # ---------------------------------------------------------------- live simulated session in focus mode
                page.goto(base)
                page.wait_for_selector("h2")
                c = api(page, "collections", {"name": "UX focus test", "description": "", "controls": [["aileron", "centred"], ["throttle", "oneway"]]})
                page.evaluate("cid=>localStorage.setItem('upl-tx-'+cid,JSON.stringify({profile:'frsky-qx7',mode:1,custom:{}}))", c["id"])
                api(page, f"collections/{c['id']}/sessions", {"mode": "sim", "world": "demo250k", "seconds": 2, "autonomous": True, "loop_budget": 16})
                page.goto(base + "#/run")
                page.wait_for_selector("#rvhead h2")
                page.wait_for_selector("#pd", timeout=20000)
                page.keyboard.press("f")
                page.wait_for_selector(".focus:not([hidden])")
                check(page.locator(".focus .practice-banner").inner_text().startswith("SIMULATED"), "focus mode labels a simulated session SIMULATED")
                seen_aileron, answered = False, 0
                t0 = time.time()
                while time.time() - t0 < 120 and not seen_aileron:
                    head = page.locator(".focus-head").inner_text() if page.locator(".focus-head").count() else ""
                    whole = page.locator(".focus-main").inner_text() if page.locator(".focus-main").count() else ""
                    if head.startswith(("AILERON", "THROTTLE")):
                        line = page.locator(".focus-line").inner_text()
                        seen_aileron = True
                        want = "Right stick — horizontal axis" if head.startswith("AILERON") else "Right stick — vertical axis"
                        check(line.startswith(want), "mode 1 live prompt %s: %s" % (head, line))
                        check("no target duration" in page.locator("[data-live-time]").inner_text(), "engine prompt shows elapsed time, no invented target")
                        break
                    if page.locator(".focus [data-done]").count():
                        before = whole
                        page.wait_for_timeout(650)
                        page.locator(".focus [data-done]").click()
                        answered += 1
                        try:
                            poll(page, "h=>!document.querySelector('.focus-main')||document.querySelector('.focus-main').innerText!==h", before, timeout=20)
                        except TimeoutError:
                            print("stuck on", before, api(page, "state")["running"], page.evaluate("UPL.guide.LOG.slice(-6)"))
                            raise
                    else:
                        page.wait_for_timeout(300)
                check(seen_aileron, "a live stick prompt reached focus mode after %d answers" % answered)
                check(answered >= 1, "Done in focus mode answers the engine prompt")
                page.locator(".focus [data-stop]").click()
                for _ in range(60):
                    st = api(page, "state")
                    if not st["running"]:
                        break
                    time.sleep(.5)
                st = api(page, "state")
                check(not st["running"] and st["last"]["status"] in ("stopped", "finished"), "STOP in focus mode stops the session (%s)" % st["last"]["status"])
                sess = api(page, f"collections/{c['id']}")["sessions"][0]
                check(sess["captures"] > 0, "captures kept after stop (%d)" % sess["captures"])
                log = page.evaluate("UPL.guide.LOG.map(r=>r.event)")
                check("instruction_shown" in log and "operator_press_done" in log and "operator_press_stop" in log, "UI cue log records shown instructions and presses")
                page.keyboard.press("Escape")

                # ---------------------------------------------------------------- P51 page
                page.goto(base + "p51")
                page.wait_for_selector("[data-p51card=D1].act")
                d1 = page.locator("[data-p51card=D1]").inner_text()
                check("Receiver number (RX)" in d1 and "08" in d1 and "Option" in d1, "P51 D1 shows EdgeTX RX and Option as settings")
                check(page.locator("#stopbar").get_attribute("hidden") is not None, "RF stop bar hidden while no control run is active")
                check("RF control disabled" in page.locator("header").inner_text() and page.locator("#control").is_disabled(), "P51 header states the superseded RF control is disabled, matching the disabled button")
                check(page.locator("#controlstop.btn-stop").count() == 1, "emergency RF stop uses the stop style")

                # ---------------------------------------------------------------- resolutions
                for w, h in ((1366, 768), (1920, 1080), (1280, 720)):
                    page.set_viewport_size({"width": w, "height": h})
                    for url in ("#/", f"#/c/{c['id']}", "#/caps", "#/hw", "p51", "guide"):
                        page.goto(base + url if not url.startswith("#") else base + url)
                        page.wait_for_timeout(400)
                        check(no_overflow(page), f"{w}x{h} {url}: no horizontal overflow")
                br.close()
        finally:
            proc.terminate()
            proc.wait(10)
    failed = [m for ok, m in RESULTS if not ok]
    print("\n%d checks, %d failed" % (len(RESULTS), len(failed)))
    for m in failed:
        print("  FAILED:", m)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
