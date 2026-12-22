#!/usr/bin/env python3
"""G-10 in the page: the port is chosen by name from a list that opens nothing, nothing is preselected, "do not open"
entries can't be chosen, the loaded record is shown, and a refused or busy port is said in plain words.

Real application and backend; no real port is opened. The port list is replaced in the page's network (this computer
may have no serial port, and the test must not depend on one); the backend's own listing is tested in
milestone-e/tests/test_real_port.py. A busy port's answer is the backend's own words (workbench.PORT_WORDS).
    NM=... python3 tools/ux/test_real_port_gui.py"""
import json, os, shutil, signal, socket, subprocess, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "milestone-e" / "backend"))
import workbench as W  # noqa: E402

results = []
PORTS = {"ok": True, "opened": 0, "note": "listed from the operating system's device list; no port was opened", "ports": [
    {"port": "/dev/ttyACM0", "vid_pid": "1EAF:0004", "what": "STM32duino (Maple) USB serial", "caution": "firmware unknown until it answers",
     "do_not_open": False, "in_use": None, "choosable": True},
    {"port": "/dev/ttyACM1", "vid_pid": "1EAF:0003", "what": "STM32duino (Maple) DFU bootloader", "caution": "do not open: a flashing tool uses this",
     "do_not_open": True, "in_use": None, "choosable": False}]}


def check(ok, text):
    results.append((bool(ok), text)); print(("ok   " if ok else "FAIL ") + text, flush=True)


def main():
    t = Path(tempfile.mkdtemp(prefix="realportgui"))
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); base = f"http://127.0.0.1:{port}/"
    env = {**os.environ, "WORKBENCH_DIR": str(t / "wb")}
    for k in ("HDNG_WORKBENCH_FIXTURE", "HDNG_STAGE_POLICY", "RC_LAB_AUTHORIZATION"):
        env.pop(k, None)
    app = subprocess.Popen([sys.executable, str(ROOT / "hopdiag-ng/app/hdng_app.py"), "--root", str(t / "d"), "--http-port", str(port), "--no-browser"],
                           env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=os.environ.get("HDNG_CHROMIUM") or shutil.which("google-chrome") or shutil.which("chromium"),
                                    headless=True, args=["--disable-background-networking", "--disable-component-update", "--disable-sync"])
            pg = br.new_page(viewport={"width": 1440, "height": 1000}); pg.set_default_timeout(10000)
            listed, opens, busy = [0], [], [False]

            def route(r):
                u = r.request.url
                if u.endswith("/api/workbench/ports"):
                    listed[0] += 1
                    return r.fulfill(status=200, content_type="application/json", body=json.dumps(dict(PORTS, mode="emulated", hardware=False)))
                if u.endswith("/api/workbench/session/open"):
                    b = json.loads(r.request.post_data or "{}"); opens.append(b)
                    if busy[0]:
                        err = {"code": "PORT_BUSY", "message": W.PORT_WORDS["PORT_BUSY"].format(port=b.get("port")), "recoverable": True, "rule": "port"}
                        return r.fulfill(status=409, content_type="application/json", body=json.dumps({"ok": False, "mode": "emulated", "hardware": False, "error": err}))
                r.continue_()
            pg.route("**/api/workbench/**", route)
            for _ in range(100):
                try:
                    pg.goto(base + "#/workbench"); break
                except Exception:
                    time.sleep(.2)
            pg.wait_for_selector("[data-stage-panel]"); pg.locator("[data-stage=open]").click(); pg.wait_for_selector("[data-stage-panel=open]")
            check(listed[0] == 0 and pg.locator("input[name=wbport]").count() == 0, "nothing is listed, opened or chosen before the operator asks")
            au = pg.locator("[data-authorization-loaded]").inner_text()
            check("none usable" in au, f"the page shows which record is loaded: '{au[:90]}'")
            pg.locator("#wbportlist").click(); pg.wait_for_selector("input[name=wbport]")
            radios = pg.locator("input[name=wbport]")
            check(radios.count() == 2 and not any(radios.nth(i).is_checked() for i in range(2)), "two ports listed, none preselected")
            check(pg.locator("[data-port='/dev/ttyACM1'] input").is_disabled() and pg.locator("[data-port='/dev/ttyACM0'] input").is_enabled(),
                  "the bootloader (do not open) can't be chosen; the module's port can")
            check(opens == [], "listing sent no open")
            pg.locator("input[name=wbmode][value=serial-real]").check(); pg.locator("#wbopen").click()
            pg.wait_for_function("() => (document.querySelector('#wbmsg') || {}).innerText", timeout=5000)   # the page's answer, not before
            msg = pg.locator("#wbmsg").inner_text()
            check(opens == [] and "choose the module's port" in msg, f"Open without a chosen port sends nothing and says why: '{msg[:80]}'")
            pg.locator("[data-port='/dev/ttyACM0'] input").check(); pg.locator("#wbopen").click()
            pg.wait_for_function("() => { const m = document.querySelector('#wbmsg'); return m && m.innerText && !m.innerText.includes('PORT_NOT_FOUND'); }", timeout=10000)
            msg = pg.locator("#wbmsg").inner_text()
            check(opens[-1] == {"mode": "serial", "port": "/dev/ttyACM0", "fixture_profile": "e1", "fixture_scenario": "normal"} and "HARDWARE_NOT_AUTHORIZED" in msg,
                  f"the chosen port is asked for by name; without a record the backend refuses: '{msg[:100]}'")
            busy[0] = True; pg.locator("#wbopen").click(); pg.wait_for_function("() => document.querySelector('#wbmsg').innerText.includes('PORT_BUSY')")
            msg = pg.locator("#wbmsg").inner_text()
            check("another program" in msg and "/dev/ttyACM0" in msg, f"a busy port is said in plain words: '{msg[:110]}'")
            br.close()
    finally:
        app.send_signal(signal.SIGTERM); app.wait(10); shutil.rmtree(t, ignore_errors=True)
    bad = [x for ok, x in results if not ok]
    print(f"\n{len(results)} checks, {len(bad)} failed" + "".join("\n  FAILED: " + x for x in bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
