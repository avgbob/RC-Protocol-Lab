#!/usr/bin/env python3
"""Acceptance tests for what the Workbench page may claim (coordination findings PG-1, PG-2, PG-3), through the real
application in headless Chromium against the GUI's own fixture backend (HDNG_WORKBENCH_FIXTURE=1).

PG-1  after STOP CONTROL and arming again, or after a baseline restore, nothing is effective until a new apply is read
      back: no "effective", no run.
PG-2  an answer that says "effective" while its own readback is missing or contradicts the expected values (digest,
      source, bind context) is never shown as effective and offers no run.
PG-3  mode "fixture"/"emulated" with hardware: true is shown as contradictory, an answer without a mode as unlabelled;
      neither is shown as hardware, neither offers a run.
The lies come from fixture scenarios that violate the contract on purpose. Nothing here touches firmware or hardware.
    python3 tools/ux/test_evidence_claims.py [--shots DIR]"""
import os, re, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SHOTS = Path(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else None
RES = []


def check(ok, msg):
    RES.append((bool(ok), msg)); print(("ok   " if ok else "FAIL ") + msg, flush=True)


def main():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    with tempfile.TemporaryDirectory() as d:
        # a copy of the example policy that this test replaces while the page is open (point 3)
        import json as _j
        ex = ROOT / "hopdiag-ng/app/stage_policy.example.json"; pol = _j.loads(ex.read_text())
        (Path(d) / pol["plan"]["path"]).write_bytes((ex.parent / pol["plan"]["path"]).read_bytes())
        pfile = Path(d) / "policy.json"; pfile.write_text(_j.dumps(pol))
        proc = subprocess.Popen([sys.executable, str(ROOT / "hopdiag-ng/app/hdng_app.py"), "--root", d, "--http-port", str(port), "--no-browser"],
                                env=dict(os.environ, HDNG_WORKBENCH_FIXTURE="1", HDNG_STAGE_POLICY=str(pfile)), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{port}/"
        try:
            with sync_playwright() as pw:
                br = pw.chromium.launch(executable_path=os.environ.get("HDNG_CHROMIUM") or shutil.which("google-chrome") or shutil.which("chromium"), headless=True)
                page = br.new_context(viewport={"width": 1440, "height": 900}).new_page(); page.set_default_timeout(10000)
                errors = []; page.on("pageerror", lambda e: errors.append(str(e)))
                for _ in range(80):
                    try: page.goto(base); break
                    except Exception: time.sleep(.2)
                page.evaluate("localStorage.setItem('upl-mode', JSON.stringify('research'))"); page.reload()
                api = lambda p, m="GET", b=None: page.evaluate("([p,m,b]) => fetch('/api/workbench/'+p,{method:m,headers:authHeaders(),body:b?JSON.stringify(b):undefined}).then(r=>r.json())", [p, m, b])

                def stage(k): page.locator(f"[data-stage={k}]").click(); page.wait_for_selector(f"[data-stage-panel={k}]")

                def ready(scen="normal"):
                    page.goto(base + "#/workbench"); page.wait_for_selector("[data-stage-panel]"); stage("open")
                    page.locator("[data-stage-panel=open] details summary").click(); page.select_option("#fxscen", scen)
                    page.locator("#wbopen").click(); page.wait_for_selector("[data-stage-panel=caps]"); arm()

                def arm():
                    stage("arm"); page.locator("#wbarm").click(); page.wait_for_selector("dialog[open]")
                    for b in page.locator("dialog [data-conf]").all(): b.check()
                    page.locator("#wblease").fill("90"); page.locator("#wbarmyes").click(); page.wait_for_selector("[data-stage-panel=apply]")

                def apply(cid="ref-RX01", bind=None):
                    page.locator(f"[data-pick='{cid}']").click(); stage("apply")
                    if bind: page.locator("#wbbind").check(); page.locator("#wbbinds").fill(str(bind))
                    page.locator("#wbapply").click(); page.wait_for_selector("[data-stage-panel=readback]")

                def claims():
                    """True if any part of the page tells the operator the candidate is effective now, or offers a run."""
                    stage("readback"); t = page.locator("[data-stage-panel=readback]").inner_text()
                    eff = bool(re.search(r"(?<!NOT )EFFECTIVE:", t)) or page.locator("[data-stage-panel=readback] [data-goto=run]").count() > 0
                    stage("run"); run = page.locator("#wbauth").count() > 0
                    return eff or run

                def shot(n):
                    if SHOTS: SHOTS.mkdir(parents=True, exist_ok=True); page.screenshot(path=str(SHOTS / f"{n}.png"))

                # control: an honest effective readback is believed
                ready(); apply(); check(claims(), "control: an honest effective readback is shown effective and offers a run")
                page.locator("#dstop").click(); page.wait_for_timeout(800)

                # PG-1
                ready(); apply(); page.locator("#dstop").click(); page.wait_for_timeout(1500); arm()
                check(not claims(), "PG-1: STOP CONTROL, armed again, nothing applied: not effective, no run")
                r = api("experiment/start", "POST", {"candidate_id": "ref-RX01", "authorization_text": "I authorize this aircraft-off run of ref-RX01"})
                check(r.get("error", {}).get("code") == "NOT_EFFECTIVE", "PG-1: the fixture backend also refuses that run (NOT_EFFECTIVE)")
                page.locator("#dstop").click(); page.wait_for_timeout(500)
                ready(); apply(); api("restore-baseline", "POST", {}); page.goto(base + "#/candidates"); page.goto(base + "#/workbench"); page.wait_for_selector("[data-stage-panel]")
                check(not claims(), "PG-1: baseline restored under computer control: not effective, no run"); shot("pg1-restore")
                page.locator("#dstop").click(); page.wait_for_timeout(500)
                # D7: leaving the page while the computer owns the module hands control back
                ready(); apply(); page.reload(); page.wait_for_selector("[data-stage-panel]"); page.wait_for_timeout(800)
                check(api("state").get("ownership") == "radio", "D7: reloading or closing the page while armed sends STOP CONTROL")

                # PG-2
                for scen, bind, what, marker in (("lie_no_readback", None, "no readback", "no-readback"), ("lie_digest", None, "digest differs", "contradicted"),
                                                 ("lie_src", None, "source is RX00", "contradicted"), ("lie_no_bind", 5, "bind requested, readback says none", "contradicted"),
                                                 ("bd2_effective", None, "radio bind context", "not-effective-bd2")):
                    ready(scen); apply(bind=bind)
                    c = claims(); stage("readback"); got = page.locator("[data-stage-panel=readback] [data-final]").first.get_attribute("data-final")
                    check(not c and got == marker, f"PG-2: 'effective' claimed but {what}: shown as {marker}, no run" + ("" if (not c and got == marker) else f" [got {got}, claims={c}]"))
                    if scen == "lie_digest": shot("pg2-digest")
                    page.locator("#dstop").click(); page.wait_for_timeout(400)

                # PG-3
                ready("label_contradictory"); apply(); t = page.locator("body").inner_text()
                check("HARDWARE-REPORTED" not in t and page.locator("[data-wb-mode=contradictory]").count() > 0 and not claims(),
                      "PG-3: fixture mode with hardware: true is shown contradictory, never as hardware, no run"); shot("pg3-contradictory")
                page.locator("#dstop").click(); page.wait_for_timeout(400)
                ready("label_missing"); apply()
                check(page.locator("[data-wb-mode=unlabelled]").count() > 0 and not claims(), "PG-3: answers without a mode are shown unlabelled, no run"); shot("pg3-unlabelled")
                page.locator("#dstop").click(); page.wait_for_timeout(400)
                # the page follows a replaced policy file without a reload (the store is keyed by the policy's SHA-256)
                ready(); page.locator("[data-pick='ref-RX01']").click(); stage("apply"); page.locator("#wbstage [data-stage-result]").wait_for()
                before = page.locator("#wbstage").inner_text()
                later = dict(pol, stage="Later stage", version="2", rules=[r for r in pol["rules"] if r["effect"] == "note"])
                pfile.write_text(_j.dumps(later)); time.sleep(1.1)
                page.goto(base + "#/candidates"); page.goto(base + "#/workbench"); page.wait_for_selector("[data-stage-panel]")
                page.locator("[data-pick='ref-RX01']").click(); stage("apply"); page.locator("#wbstage", has_text="Later stage").wait_for(timeout=8000)
                after = page.locator("#wbstage").inner_text()
                check("Outside Example stage" in before and "Inside Later stage" in after and "Example stage" not in after,
                      "a replaced policy file is followed on the same page, without a reload")
                page.locator("#dstop").click(); page.wait_for_timeout(400)
                check(not errors, "no JavaScript errors" + ("" if not errors else ": " + errors[0]))
                br.close()
        finally:
            proc.terminate(); proc.wait(10)
    bad = [m for ok, m in RES if not ok]
    print(f"\n{len(RES)} checks, {len(bad)} failed")
    for m in bad: print("  FAILED:", m)
    sys.exit(1 if bad else 0)


main()
