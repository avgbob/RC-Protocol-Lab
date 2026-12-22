#!/usr/bin/env python3
"""CF-37 (G-7): Apply sends exactly the candidate named on its button and the bind shown in the panel, or nothing, and says why.

Real application, real backend, emulated module. The page's GET answers can be held back, so that a redraw is still on its
way while the operator acts. Each entry is made once, the way an operator makes it. The request the page sends is read
from the network, not from the page.

    NM=... python3 tools/ux/test_apply_redraw.py [runs]"""
import json, os, shutil, signal, socket, subprocess, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
N = int((sys.argv[1:] or [3])[0])
results = []


def check(ok, text):
    results.append((bool(ok), text)); print(("ok   " if ok else "FAIL ") + text, flush=True)


def main():
    t = Path(tempfile.mkdtemp(prefix="applyredraw"))
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); base = f"http://127.0.0.1:{port}/"
    env = {**os.environ, "WORKBENCH_DIR": str(t / "wb")}; env.pop("HDNG_WORKBENCH_FIXTURE", None); env.pop("HDNG_STAGE_POLICY", None)
    app = subprocess.Popen([sys.executable, str(ROOT / "hopdiag-ng/app/hdng_app.py"), "--root", str(t / "d"), "--http-port", str(port), "--no-browser"],
                           env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=os.environ.get("HDNG_CHROMIUM") or shutil.which("google-chrome") or shutil.which("chromium"),
                                    headless=True, args=["--disable-background-networking", "--disable-component-update", "--disable-sync"])
            pg = br.new_page(viewport={"width": 1440, "height": 1000}); pg.set_default_timeout(10000)
            sent, hold = [], [0.0]
            for _ in range(100):
                try:
                    pg.goto(base + "#/workbench"); break
                except Exception:
                    time.sleep(.2)

            def route(r):
                if r.request.url.endswith("/workbench/apply"):
                    sent.append(json.loads(r.request.post_data))
                if hold[0] and r.request.method == "GET":
                    time.sleep(hold[0])
                r.continue_()
            pg.route("**/api/workbench/**", route)

            def stage(k):
                pg.locator(f"[data-stage={k}]").click(); pg.wait_for_selector(f"[data-stage-panel={k}]")

            def settled():
                pg.wait_for_function("() => !document.querySelector('main [data-redraw-pending], main[data-redraw-pending]')")

            def ready(pick="ref-RX01"):
                hold[0] = 0; pg.wait_for_selector("[data-stage-panel]"); stage("open")
                pg.locator("input[name=wbmode][value=emulated]").check(); pg.locator("#wbopen").click(); pg.wait_for_selector("[data-stage-panel=caps]")
                stage("arm"); pg.locator("#wbarm").click(); pg.wait_for_selector("dialog[open]")
                for b in pg.locator("dialog [data-conf]").all():
                    b.check()
                pg.locator("#wblease").fill("60"); pg.locator("#wbarmyes").click(); pg.wait_for_selector("[data-stage-panel=apply]")
                pg.locator(f"[data-pick='{pick}']").click(); pg.wait_for_selector("[data-stage-panel=candidate]"); stage("apply"); settled()

            def redraw_started():
                """Click the Apply stage again (the old panel stays while the page waits for the backend); a redraw is now on its way."""
                pg.evaluate("document.querySelector('[data-stage=apply]').click()")
                return pg.evaluate("() => document.querySelector('main').hasAttribute('data-redraw-pending')")

            # 1. the bind entered once while a redraw is on its way, with the backend answering late
            for i in range(N):
                ready(); hold[0] = 0.4; sent.clear()
                pending = redraw_started()
                # once, at once, into the panel on the screen while the redraw is still on its way
                pg.evaluate("""() => { document.querySelector('#wbbind').click(); const v = document.querySelector('#wbbinds');
                                       v.value = '10'; v.dispatchEvent(new Event('input', {bubbles: true})); }""")
                settled()
                shown = pg.evaluate("() => { const b = document.querySelector('#wbbind'), v = document.querySelector('#wbbinds'); return b && b.checked ? v.value : null; }")
                pg.locator("#wbapply").click(); pg.wait_for_selector("[data-stage-panel=readback]", timeout=15000)
                check(shown == "10" and len(sent) == 1 and sent[0].get("bind_s") == 10 and sent[0]["candidate_id"] == "ref-RX01",
                      f"run {i + 1}: bind entered once while a redraw was on its way ({'marked' if pending else 'not marked'} on the page): still shown after it ({shown}), sent {sent}")

            # 2. another candidate picked, then Apply on the panel still showing the old one: nothing is sent, and the page says why
            for i in range(N):
                ready(); hold[0] = 0.4; sent.clear()
                label = pg.evaluate("""() => { document.querySelector("[data-pick='ref-RX04']").click();
                                              const b = document.querySelector('#wbapply'); const t = b.textContent; b.click(); return t; }""")
                settled(); pg.wait_for_timeout(300)
                why = pg.locator("[data-banner=apply-refused]").inner_text() if pg.locator("[data-banner=apply-refused]").count() else ""
                check(label.strip() == "Apply ref-RX01" and sent == [] and "Nothing was sent" in why and "ref-RX04" in why,
                      f"run {i + 1}: Apply pressed on '{label.strip()}' after ref-RX04 was picked: sent {sent or 'nothing'}; the page says why")
                # then the operator goes to Apply for the candidate now picked: the button and the request agree
                stage("apply"); settled(); hold[0] = 0
                btn = pg.locator("#wbapply").inner_text().strip()
                pg.locator("#wbapply").click(); pg.wait_for_selector("[data-stage-panel=readback]", timeout=15000)
                check(btn == "Apply ref-RX04" and len(sent) == 1 and sent[0] == {"candidate_id": "ref-RX04"},
                      f"run {i + 1}: then '{btn}' sends exactly {sent}; the earlier refusal is cleared: {pg.locator('[data-banner=apply-refused]').count() == 0}")

            # 3. a bind entered for one candidate is not carried into another candidate's panel
            ready(); hold[0] = 0; sent.clear()
            pg.locator("#wbbind").check(); pg.locator("#wbbinds").fill("10")
            pg.locator("[data-pick='ref-RX04']").click(); pg.wait_for_selector("[data-stage-panel=candidate]"); stage("apply"); settled()
            dropped = pg.locator("[data-banner=bind-dropped]").inner_text() if pg.locator("[data-banner=bind-dropped]").count() else ""
            check(not pg.locator("#wbbind").is_checked() and pg.locator("#wbbinds").input_value() == "" and "ref-RX01" in dropped and "10 s" in dropped,
                  f"a bind entered for ref-RX01 is not shown, or sent, for ref-RX04, and the page says it was dropped: '{dropped}'")
            pg.locator("#wbapply").click(); pg.wait_for_selector("[data-stage-panel=readback]", timeout=15000)
            check(sent == [{"candidate_id": "ref-RX04"}], f"Apply ref-RX04 sends no bind: {sent}")

            # 4. the page's own 1.5 s refresh redraws after another window changed the state: the entry survives it
            for i in range(N):
                ready(); hold[0] = 0; sent.clear()
                pg.locator("#wbbind").check(); pg.locator("#wbbinds").fill("10"); pg.locator("h2").first.click()   # entered, field left
                pg.evaluate("fetch('/api/workbench/apply', {method: 'POST', headers: authHeaders(), body: JSON.stringify({candidate_id: 'ref-RX00'})})")
                pg.wait_for_timeout(3500); sent.clear()                                # the refresh has seen the change and drawn again
                shown = pg.evaluate("() => { const b = document.querySelector('#wbbind'), v = document.querySelector('#wbbinds'); return b && b.checked ? v.value : null; }")
                btn = pg.locator("#wbapply").inner_text().strip()
                pg.locator("#wbapply").click(); pg.wait_for_timeout(2500)
                check(shown == "10" and btn == "Apply ref-RX01" and sent == [{"candidate_id": "ref-RX01", "bind_s": 10}],
                      f"run {i + 1}: after the refresh drew the page again, the bind is still shown ({shown}) and '{btn}' sends {sent}")

            # 5. no second Apply while one is on its way, even if a redraw lands meanwhile
            ready(); hold[0] = 0; sent.clear()
            pg.evaluate("""() => { const b = document.querySelector('#wbapply'); b.click();
                                   document.querySelector('[data-stage=apply]').click(); }""")
            pg.wait_for_timeout(200)
            again = pg.locator("#wbapply")
            dis = again.count() == 0 or again.is_disabled()
            pg.wait_for_selector("[data-stage-panel=readback]", timeout=15000)
            check(dis and len(sent) == 1, f"while an Apply is on its way the redrawn button is disabled ({dis}); requests sent: {len(sent)}")
            br.close()
    finally:
        app.send_signal(signal.SIGTERM); app.wait(10); shutil.rmtree(t, ignore_errors=True)
    bad = [x for ok, x in results if not ok]
    print(f"\n{len(results)} checks, {len(bad)} failed" + ("".join("\n  FAILED: " + x for x in bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
