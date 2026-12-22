#!/usr/bin/env python3
"""H-9 (planner's 0026): what the page reports as the firmware's readback is what the firmware runs now, and the
evidence page says what the run record's diagnostic holds.

Real application, real backend, emulated module. A change at the radio is made through the backend's emulator event
(as another window would), and the page is then left alone: no click, it must follow by itself.
    NM=... python3 tools/ux/test_reported_now.py"""
import json, os, shutil, signal, socket, subprocess, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
results = []


def check(ok, text):
    results.append((bool(ok), text)); print(("ok   " if ok else "FAIL ") + text, flush=True)


def main():
    t = Path(tempfile.mkdtemp(prefix="reportednow"))
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); base = f"http://127.0.0.1:{port}/"
    env = {**os.environ, "WORKBENCH_DIR": str(t / "wb")}; env.pop("HDNG_WORKBENCH_FIXTURE", None); env.pop("HDNG_STAGE_POLICY", None)
    app = subprocess.Popen([sys.executable, str(ROOT / "hopdiag-ng/app/hdng_app.py"), "--root", str(t / "d"), "--http-port", str(port), "--no-browser"],
                           env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=os.environ.get("HDNG_CHROMIUM") or shutil.which("google-chrome") or shutil.which("chromium"),
                                    headless=True, args=["--disable-background-networking", "--disable-component-update", "--disable-sync"])
            pg = br.new_page(viewport={"width": 1440, "height": 1000}); pg.set_default_timeout(10000)
            for _ in range(100):
                try:
                    pg.goto(base + "#/workbench"); break
                except Exception:
                    time.sleep(.2)

            def stage(k):
                pg.locator(f"[data-stage={k}]").click(); pg.wait_for_selector(f"[data-stage-panel={k}]")

            def other_window(path, body):
                return pg.evaluate("([p, b]) => fetch('/api/workbench/' + p, {method: 'POST', headers: authHeaders(), body: JSON.stringify(b)}).then(r => r.json())", [path, body])

            def firmware_cfg():
                return pg.evaluate("() => fetch('/api/workbench/state', {headers: authHeaders()}).then(r => r.json()).then(j => j.effective)")

            def eventually(fn, timeout=6.0):
                end = time.time() + timeout
                while time.time() < end:
                    v = fn()
                    if v:
                        return v
                    pg.wait_for_timeout(250)
                return fn()

            pg.wait_for_selector("[data-stage-panel]"); stage("open")
            pg.locator("input[name=wbmode][value=emulated]").check(); pg.locator("#wbopen").click(); pg.wait_for_selector("[data-stage-panel=caps]")
            now = lambda: pg.locator("[data-effective-now]").inner_text()
            first = now()
            check("RX00" in first and "550800148F" in first, f"at open the page shows what the firmware runs: {first}")

            # 1. the radio owns the module; the receiver number changes at the radio; no click
            other_window("emulator/event", {"event": "radio_tx_change"})
            shown = eventually(lambda: "RX01" in now() and now())
            check(shown and "55090013F1" in shown, f"receiver number changed at the radio: the page follows without a click: {now()}")

            # 2. a bind started at the radio: bd=2 is shown; no click
            other_window("emulator/event", {"event": "radio_bind"})
            shown = eventually(lambda: "bd=2" in now() and now())
            check(bool(shown), f"bind started at the radio: the page shows bd=2 without a click: {now()}")

            # 3. after a candidate was applied and STOP CONTROL: the reported column follows a change at the radio
            other_window("session/open", {"mode": "emulated"}); pg.wait_for_timeout(2000)
            stage("arm"); pg.locator("#wbarm").click(); pg.wait_for_selector("dialog[open]")
            for b in pg.locator("dialog [data-conf]").all():
                b.check()
            pg.locator("#wblease").fill("60"); pg.locator("#wbarmyes").click(); pg.wait_for_selector("[data-stage-panel=apply]")
            pg.locator("[data-pick='ref-RX01']").click(); pg.wait_for_selector("[data-stage-panel=candidate]"); stage("apply")
            pg.locator("#wbapply").click(); pg.wait_for_selector("[data-stage-panel=readback]", timeout=15000)
            pg.locator("#dstop").click(); pg.wait_for_timeout(2000); stage("readback")
            other_window("emulator/event", {"event": "radio_tx_change"})
            want = firmware_cfg()
            col = lambda: pg.locator("table.reqrep").first.inner_text()
            shown = eventually(lambda: want["digest"] in col() and col())
            check(bool(shown) and want["src"] in col(), f"after STOP, receiver changed at the radio: the Reported column shows {want['src']} {want['digest']} without a click")

            # 4. the evidence page says what the run record's diagnostic holds
            other_window("session/open", {"mode": "emulated"}); pg.wait_for_timeout(2000)
            stage("arm"); pg.locator("#wbarm").click(); pg.wait_for_selector("dialog[open]")
            for b in pg.locator("dialog [data-conf]").all():
                b.check()
            pg.locator("#wblease").fill("60"); pg.locator("#wbarmyes").click(); pg.wait_for_selector("[data-stage-panel=apply]")
            pg.locator("[data-pick='ref-RX01']").click(); pg.wait_for_selector("[data-stage-panel=candidate]"); stage("apply")
            pg.locator("#wbapply").click(); pg.wait_for_selector("[data-stage-panel=readback]", timeout=15000)
            stage("run"); sentence = pg.locator("#wbsentence").inner_text(); pg.locator("#wbauth").fill(sentence); pg.locator("#wbstart").click()
            pg.wait_for_selector("#wbstop"); pg.locator("#wbstop").click(); pg.wait_for_selector("[data-diagnostic]")
            dg = pg.locator("[data-diagnostic]").inner_text(); panel = pg.locator("[data-stage-panel=record]").inner_text()
            check("undefined" not in panel and "readback dg" in dg and "epoch" in dg, f"evidence page, diagnostic log: '{dg}'; no 'undefined' on the panel")
            br.close()
    finally:
        app.send_signal(signal.SIGTERM); app.wait(10); shutil.rmtree(t, ignore_errors=True)
    bad = [x for ok, x in results if not ok]
    print(f"\n{len(results)} checks, {len(bad)} failed" + "".join("\n  FAILED: " + x for x in bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
