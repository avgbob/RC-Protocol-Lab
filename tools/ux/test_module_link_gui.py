#!/usr/bin/env python3
"""The page and the module link (G-5): the page decides nothing, shows the backend's answer and its reason, and labels
follow the backend's `hardware` value. Real application, real backend, emulated module behind a virtual port; no real
port is opened. The test record, plan and policy are written here and are invented.
    NM=arm-none-eabi-nm python3 tools/ux/test_module_link_gui.py"""
import datetime as dt, hashlib, json, os, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "milestone-e/backend")]
RES = []


def check(ok, msg):
    RES.append((bool(ok), msg)); print(("ok   " if ok else "FAIL ") + msg, flush=True)


def app(d, env_extra):
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    env = dict(os.environ, **env_extra); env.pop("HDNG_WORKBENCH_FIXTURE", None)
    p = subprocess.Popen([sys.executable, str(ROOT / "hopdiag-ng/app/hdng_app.py"), "--root", str(d), "--http-port", str(port), "--no-browser",
                          "--stage-policy", "example"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return p, f"http://127.0.0.1:{port}/"


def main():
    import workbench as W
    _, img = W.load_image("e3")
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        ex = json.loads((ROOT / "hopdiag-ng/app/stage_policy.example.json").read_text())
        plan = (ROOT / "hopdiag-ng/app" / ex["plan"]["path"]).read_bytes(); (d / "plan.json").write_bytes(plan)
        rec = {"format": "rc-lab-authorization/1", "test": True, "issued_by": "test", "image_sha256": img["binary_sha256"], "fw": "p51r2e3",
               "session": {"id": "gui-test", "not_after_utc": (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")},
               "plan": {"path": "plan.json", "sha256": hashlib.sha256(plan).hexdigest()}, "configurations": ["X1", "X2"], "bind_s": 7}
        (d / "record.json").write_text(json.dumps(rec))
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=os.environ.get("HDNG_CHROMIUM") or shutil.which("google-chrome") or shutil.which("chromium"), headless=True)

            def page_for(base):
                pg = br.new_context(viewport={"width": 1440, "height": 900}).new_page(); pg.set_default_timeout(15000)
                for _ in range(80):
                    try: pg.goto(base); break
                    except Exception: time.sleep(.2)
                pg.evaluate("localStorage.setItem('upl-mode', JSON.stringify('research'))"); pg.reload(); pg.wait_for_selector("header.appbar")
                return pg

            def open_with(pg, base, pick):
                pg.goto(base + "#/workbench"); pg.wait_for_selector("[data-stage-panel]")
                pg.locator("[data-stage=open]").click(); pg.wait_for_selector("[data-stage-panel=open]")
                pg.locator(f"input[name=wbmode][value={pick}]").check(); pg.locator("#wbopen").click(); pg.wait_for_timeout(2500)

            # 1. no record: the backend refuses, the page shows the refusal and opens nothing
            p, base = app(d / "a", {"RC_LAB_AUTHORIZATION": str(d / "missing.json")})
            try:
                pg = page_for(base); open_with(pg, base, "serial-virtual")
                e = pg.locator("#wbmsg [data-refusal-kind]")
                check(e.count() == 1 and e.get_attribute("data-refusal-kind") == "record" and "HARDWARE_NOT_AUTHORIZED" in e.inner_text(),
                      "no record: the page shows the backend's refusal and its kind (authorization record)")
                st = pg.evaluate("fetch('/api/workbench/state',{headers:authHeaders()}).then(r=>r.json())")
                check(not st.get("session_id") and "HARDWARE-REPORTED" not in pg.locator("body").inner_text(), "no record: no session is open, nothing claims hardware")
                open_with(pg, base, "serial-real"); e = pg.locator("#wbmsg [data-refusal-kind]")
                # G-10: a real port is chosen by name from the list; with none chosen nothing is asked of the backend
                check(e.count() == 1 and "choose the module's port" in e.inner_text(), "a real port without a chosen name: nothing is opened, the page says why")
            finally:
                p.terminate(); p.wait(10)
            # 2. with a test record: the virtual link opens, labelled as no hardware, with the record and ceilings shown
            p, base = app(d / "b", {"RC_LAB_AUTHORIZATION": str(d / "record.json")})
            try:
                pg = page_for(base); open_with(pg, base, "serial-virtual"); pg.wait_for_selector("[data-stage-panel=caps]")
                t = pg.locator("main").inner_text()
                check(pg.locator("[data-wb-mode='serial-virtual']").count() > 0 and "HARDWARE-REPORTED" not in t and "virtual port" in t,
                      "test record: the virtual link opens and is labelled as no hardware")
                check(pg.locator("[data-session-authorization]").count() == 1 and "test record" in pg.locator("[data-session-authorization]").inner_text()
                      and pg.locator("[data-ceilings]").count() == 1, "the record and the firmware ceilings (with where each was read) are shown")
                if os.environ.get("SHOTS"): pg.screenshot(path=os.environ["SHOTS"] + "/g5-serial-virtual.png")

                # 3. labels follow the backend's hardware value (answers rewritten in the browser; no real port exists here)
                def rewrite(mode, hw):
                    def h(route):
                        r = route.fetch(); j = r.json(); j["mode"], j["hardware"] = mode, hw; route.fulfill(response=r, json=j)
                    return h
                pg.route("**/api/workbench/**", rewrite("serial", True)); pg.goto(base + "#/candidates"); pg.goto(base + "#/workbench"); pg.wait_for_timeout(2000)
                check(pg.locator("[data-wb-mode=hardware]").count() > 0, "an answer with mode serial and hardware: true is labelled HARDWARE-REPORTED")
                pg.unroute("**/api/workbench/**"); pg.route("**/api/workbench/**", rewrite("serial", False)); pg.goto(base + "#/candidates"); pg.goto(base + "#/workbench"); pg.wait_for_timeout(2000)
                check(pg.locator("[data-wb-mode=contradictory]").count() > 0 and pg.locator("[data-wb-mode=hardware]").count() == 0,
                      "mode serial with hardware: false is shown as contradictory, never as hardware")
                pg.unroute("**/api/workbench/**")
            finally:
                p.terminate(); p.wait(10)
            br.close()
    bad = [m for ok, m in RES if not ok]
    print(f"\n{len(RES)} checks, {len(bad)} failed")
    sys.exit(1 if bad else 0)


main()
