#!/usr/bin/env python3
"""Concept D acceptance tests (T-1 … T-11) against the real, integrated application (hdng_app.py), headless Chromium.

    python3 tools/ux/test_concept_d.py [--shots DIR]

Everything runs offline: the Workbench backend answers in fixture mode (no firmware, no model, no port), and the
preset campaign uses a preserved R2 bench capture through the existing import path. No port is opened, nothing is
flashed and nothing transmits. Each check prints ok/FAIL; the exit code is the number of failures (capped at 1)."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "hopdiag-ng" / "app" / "hdng_app.py"
SHOTS = Path(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else None
RESULTS = []


def check(ok, msg):
    RESULTS.append((bool(ok), msg))
    print(("ok   " if ok else "FAIL ") + msg)


def chromium():
    return os.environ.get("HDNG_CHROMIUM") or shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chromium-browser")


def shot(page, name):
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SHOTS / f"{name}.png"))


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def main():
    port = free_port()
    with tempfile.TemporaryDirectory() as d:
        proc = subprocess.Popen([sys.executable, str(APP), "--root", d, "--http-port", str(port), "--no-browser"],
                                env=dict(os.environ, HDNG_WORKBENCH_FIXTURE="1"),   # fixture profiles; the real backend: test_workbench_e2e.py --backend
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{port}/"
        try:
            with sync_playwright() as pw:
                br = pw.chromium.launch(executable_path=chromium(), headless=True, args=["--no-sandbox"])
                ctx = br.new_context(viewport={"width": 1440, "height": 900})
                page = ctx.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                requests = []
                page.on("request", lambda r: requests.append(r.url))
                for _ in range(80):
                    try:
                        page.goto(base); break
                    except Exception:
                        time.sleep(.2)
                page.wait_for_selector("header.appbar")
                api = lambda path, method="GET", body=None: page.evaluate(
                    """([p,m,b]) => fetch('/api/'+p,{method:m,headers:authHeaders(),body:b?JSON.stringify(b):undefined}).then(r=>r.json())""", [path, method, body])

                # ------------------------------------------------------------ shell, theme, modes
                check(page.locator("html").get_attribute("data-theme") == "dark", "T-11 dark theme is the default")
                page.locator("#dtheme").click()
                check(page.locator("html").get_attribute("data-theme") == "light", "T-11 theme switch changes to light")
                page.reload(); page.wait_for_selector("header.appbar")
                check(page.locator("html").get_attribute("data-theme") == "light", "T-11 theme choice persists across reloads")
                page.keyboard.press("Shift+T"); page.wait_for_timeout(100)
                check(page.locator("html").get_attribute("data-theme") == "dark", "T-11 Shift+T switches the theme")
                check(page.locator("header >> text=RECEIVE-ONLY").is_visible(), "scoped receive-only claim stays in the header")
                for name in ("Collections", "P51 R2 workflow", "Capabilities", "Hardware check", "Practice", "Acquire", "Log analysis", "Workbench", "Candidates", "Compare", "Preset campaigns"):
                    check(page.get_by_role("link", name=re.compile("^" + name)).count() >= 1, f"navigation keeps or adds '{name}'")
                strip = page.locator("#dstrip").inner_text()
                check("RF off:" in strip and "EdgeTX External RF off" in strip, "T-1 boundary strip states how RF is switched off")
                stop = page.locator("#dstop")
                check(stop.is_visible() and stop.is_disabled() and "not" in stop.get_attribute("title") and "RF off" in stop.get_attribute("title"),
                      "T-1 STOP CONTROL visible, disabled while the radio owns the module, and says it is not RF off")
                check("Session running" not in page.locator("header").inner_text() or page.locator("#runlink").is_hidden(), "idle: the 'Session running' badge is hidden")
                shot(page, "01-collections-dark")

                # T-7: no optional instrument → no error, warning or readiness failure
                bench = page.locator("#dbench").inner_text()
                check("None connected. None is required" in bench and "error" not in bench.lower(), "T-7 bench panel: no supplementary instrument is normal, not an error")

                # ------------------------------------------------------------ Workbench (fixture backend)
                page.goto(base + "#/workbench"); page.wait_for_selector("[data-stage-panel]")
                check(page.locator("[data-stage-panel=open]").is_visible(), "Workbench opens at stage 1 (open a session)")
                # the page decides nothing: choosing the serial link sends it, and the backend's refusal is shown (G-5)
                page.locator("input[name=wbmode][value=serial-virtual]").check(); page.locator("#wbopen").click()
                page.locator("#wbmsg .err").wait_for()
                check("HARDWARE_NOT_AUTHORIZED" in page.locator("#wbmsg").inner_text(), "serial link: the backend's refusal (HARDWARE_NOT_AUTHORIZED) is shown; nothing opens")
                page.locator("input[name=wbmode][value=fixture]").check()
                r = api("workbench/session/open", "POST", {"mode": "serial"})
                check(r.get("error", {}).get("code") == "HARDWARE_NOT_AUTHORIZED" and r.get("hardware") is False, "server refuses serial mode (403 HARDWARE_NOT_AUTHORIZED)")
                shot(page, "02-workbench-open")
                page.locator("#wbopen").click(); page.wait_for_selector("[data-stage-panel=caps]")
                check(page.locator("[data-wb-mode=fixture]").first.is_visible(), "every Workbench view shows the backend mode (fixture, no firmware)")
                check("none connected (normal, complete)" in page.locator("main").inner_text(), "T-7 capabilities: no supplementary instrument is 'normal, complete'")
                shot(page, "03-workbench-capabilities")
                page.locator("[data-pick='ref-RX04']").click(); page.wait_for_selector("[data-stage-panel=candidate]")
                page.locator("[data-goto=validate]").click(); page.locator("#wbval").click(); page.wait_for_selector("[data-stage-panel=arm]")
                # T-2 arm dialog
                page.locator("#wbarm").click(); page.wait_for_selector("dialog[open]")
                boxes = page.locator("dialog [data-conf]")
                check(boxes.count() == 4 and all(not boxes.nth(i).is_checked() for i in range(4)), "T-2 four confirmations, none pre-ticked")
                texts = page.locator("dialog").inner_text()
                check(all(t in texts for t in ("propellers removed", "motors disconnected", "aircraft restrained or unpowered", "transmitter failsafe checked")),
                      "T-2 confirmation texts are exactly p51ctl_link.CONFIRMATIONS")
                check(page.locator("#wblease").input_value() == "" and page.locator("#wbarmyes").is_disabled(), "T-2 lease not prefilled; Arm disabled until everything is set")
                shot(page, "04-workbench-authorize")
                page.keyboard.press("Escape"); page.wait_for_timeout(150)
                check(api("workbench/state")["ownership"] == "radio", "T-2 Escape authorizes nothing (radio still owns the module)")
                r = api("workbench/session/arm", "POST", {"confirmations": {"P": True, "M": True, "R": True}, "lease_s": 30})
                check(r.get("error", {}).get("code") == "PREREQ_MISSING", "T-2 server refuses a missing confirmation")
                page.locator("#wbarm").click(); page.wait_for_selector("dialog[open]")
                for i in range(4):
                    boxes.nth(i).check()
                page.locator("#wblease").fill("60"); page.locator("#wbarmyes").click(); page.wait_for_selector("[data-stage-panel=apply]")
                page.wait_for_timeout(300)
                check(not page.locator("#dstop").is_disabled(), "T-1 STOP CONTROL enabled once computer control is armed")
                check("COMPUTER CONTROL ARMED" in page.locator("#dstrip").inner_text(), "boundary strip shows COMPUTER CONTROL ARMED")
                page.locator("#wbapply").click(); page.wait_for_selector("[data-stage-panel=readback]")
                check(page.locator("[data-final=effective]").count() == 1, "T-3 'effective' only from the backend's readback (CFG digest equals derivation)")
                rq = page.locator("table.reqrep").first.inner_text()
                check("✖" not in rq and rq.count("✔") >= 5, "T-3 requested vs reported: every compared field matches")
                shot(page, "05-workbench-readback-effective")
                # run with typed, per-run authorization
                page.locator("[data-goto=run]").click(); page.wait_for_selector("#wbauth")
                check(page.locator("#wbauth").input_value() == "", "run authorization field is empty (never prefilled)")
                page.locator("#wbauth").fill("yes"); page.locator("#wbstart").click(); page.wait_for_selector("#wbmsg .err")
                check("AUTHORIZATION_REQUIRED" in page.locator("#wbmsg").inner_text(), "server refuses a run without the exact sentence")
                page.locator("#wbauth").fill(page.locator("#wbsentence").inner_text()); page.locator("#wbstart").click(); page.wait_for_selector("#wbobsadd")
                page.locator("input[name=wbobs][value=no_response]").check(); page.locator("#wbobsval").fill("surfaces still"); page.locator("#wbobsadd").click()
                page.locator("#wbobsn", has_text="1 recorded").wait_for()
                shot(page, "06-workbench-run")
                page.locator("#wbstop").click(); page.wait_for_selector("[data-stage-panel=record]")
                check("sealed" in page.locator("[data-stage-panel=record]").inner_text(), "evidence sealed after the run")
                runs = api("workbench/runs")["runs"]
                ev = api("workbench/evidence/" + runs[0]["run_id"])
                check(ev["run"]["observations"][0]["by"] == "operator" and ev["run"]["transaction"]["final"] == "effective",
                      "evidence holds the transaction with its readback and the operator's observation, labelled as the operator's")
                page.locator("#dstop").click(); page.wait_for_timeout(400)
                check(api("workbench/state")["ownership"] == "radio", "STOP CONTROL returns ownership to the radio")

                # mismatch / unknown / refused scenarios
                for scen, final in (("mismatch", "mismatch"), ("refused", "refused"), ("cancelled", "cancelled")):
                    api("workbench/session/open", "POST", {"mode": "fixture", "fixture_scenario": scen})
                    api("workbench/session/arm", "POST", {"confirmations": {k: True for k in "PMRF"}, "lease_s": 30})
                    t = api("workbench/apply", "POST", {"candidate_id": "ref-RX04"})
                    check(t.get("final") == final, f"T-3 scenario {scen}: final is '{final}', never effective")
                    if scen == "mismatch":
                        page.goto(base + "#/workbench"); page.wait_for_selector("[data-stage-panel]"); page.locator("[data-stage=readback]").click(); page.wait_for_timeout(300)
                        check(page.locator("[data-final=mismatch]").count() == 1 and "✖" in page.locator("table.reqrep").first.inner_text(), "T-4 readback mismatch shown field by field and blocks the run")
                        shot(page, "07-workbench-readback-mismatch")
                    api("workbench/stop", "POST", {})
                # presets-only firmware: runtime candidate refused, never rounded to a preset (T-5)
                api("workbench/session/open", "POST", {"mode": "fixture", "fixture_profile": "c4"})
                api("workbench/session/arm", "POST", {"confirmations": {k: True for k in "PMRF"}, "lease_s": 30})
                dup = api("workbench/candidates", "POST", {"duplicate_of": "ref-RX04", "label": "RX04 with A1 x40"})
                t = api("workbench/apply", "POST", {"candidate_id": dup["candidate_id"]})
                check(t.get("final") == "refused", "T-5 a runtime candidate on presets-only firmware is refused, never rounded to a preset")
                t = api("workbench/apply", "POST", {"candidate_id": "ref-RX04"})
                check(t.get("final") == "unknown", "T-10/T-3 presets-only firmware: a preset without CFG readback is 'unknown', not effective")
                api("workbench/stop", "POST", {})

                # ------------------------------------------------------------ candidate editor
                page.goto(base + "#/candidates/" + dup["candidate_id"]); page.wait_for_selector("#f-identity\\.id")
                page.locator("#f-bind\\.a1_count").fill("0"); page.wait_for_timeout(700)
                check("INVALID_A1" in page.locator("#cerrs").inner_text(), "editor: host validation codes match CANDIDATE_SCHEMA (INVALID_A1)")
                page.locator("#f-bind\\.a1_count").fill("40"); page.locator("#f-overrides\\.hops").fill("21,52,52,68"); page.wait_for_timeout(700)
                check("INVALID_HOPS" in page.locator("#cerrs").inner_text(), "editor: duplicate hop channels give INVALID_HOPS")
                page.locator("#f-overrides\\.hops").fill(""); page.locator("#f-identity\\.id").fill("0A0012"); page.wait_for_timeout(700)
                dtext = page.locator("#cderived").inner_text()
                check("550A0012" in dtext.replace(" ", ""), "editor: derived address follows the reference rule live")
                shot(page, "08-candidate-editor")
                page.locator("#csave").click()
                try:
                    page.locator("main", has_text="supersedes").wait_for(timeout=5000); saved = "cand-0A0012" in page.url
                except Exception:
                    saved = False
                check(saved, "saving creates a new revision that names what it supersedes")
                page.goto(base + "#/candidates/ref-RX00"); page.locator("main", has_text="reference · immutable").wait_for()
                check(page.locator("#f-identity\\.id").get_attribute("readonly") is not None and page.locator("#csave").count() == 0, "reference candidates are read-only")
                page.goto(base + "#/candidates"); page.wait_for_selector("main table")
                shot(page, "09-candidates")
                page.goto(base + "#/compare"); page.wait_for_selector("table.cmp")
                check(page.locator("table.cmp td.diff").count() > 0 and "pass" not in page.locator("table.cmp").inner_text().lower(), "compare: differences highlighted, no pass/fail column")
                shot(page, "10-compare")

                # ------------------------------------------------------------ preset campaign on a preserved R2 bench capture
                c = api("collections", "POST", {"name": "P51 preset campaign", "description": "Concept D test"})
                imp = api("p51/import", "POST", {"collection": c["id"], "fixture": "R2-clean-rx07-20261220-231051"})
                api(f"campaign/{c['id']}/queue", "POST", {"action": "add", "candidate_id": "ref-RX07"})
                api(f"campaign/{c['id']}/queue", "POST", {"action": "add", "candidate_id": "ref-RX05"})
                page.goto(base + f"#/campaign/{c['id']}"); page.wait_for_selector("#cqlink")
                check(page.locator("#cqguide").inner_text().count("07") >= 1 and "Receiver number" in page.locator("#cqguide").inner_text(),
                      "campaign: structured upl-instr card gives the receiver number at the radio")
                shot(page, "11-campaign")
                page.select_option("#cqref", "ref-RX07"); page.select_option("#cqsess", imp["session"]); page.locator("#cqlink").click()
                page.wait_for_selector("[data-identity]")
                check(page.locator("[data-identity]").get_attribute("data-identity") == "verified", "T-4 real R2 capture: IDENT for RX07 equals the reference derivation")
                check("record intact" in page.locator("main").inner_text(), "campaign run record sealed and intact")
                shot(page, "12-campaign-run-verified")
                page.goto(base + "p51"); page.wait_for_selector("#collection option", state="attached")
                page.select_option("#collection", c["id"]); page.dispatch_event("#collection", "change")
                page.wait_for_selector("[data-p51campaign]")
                t = page.locator("[data-p51campaign]").inner_text()
                check("1 of 2 recorded" in t and "next ref-RX05" in t and "receiver number 05" in t, "P51 page shows the campaign queue: progress and the next preset's receiver number")
                check(page.locator("details.stepcard[open]").count() == 1, "P51 plan: exactly one step card open (the active or next step)")
                shot(page, "12b-p51-campaign-queue")
                page.goto(base); page.wait_for_selector("header.appbar")
                r = api(f"campaign/{c['id']}/runs", "POST", {"candidate_id": "ref-RX05", "session_id": imp["session"]})
                check(r["run"]["identity_check"]["verdict"] == "mismatch", "T-4 the same capture checked against RX05 is a mismatch")
                rec = r["run"]
                check(rec["raw"]["sha256"] == imp["sha256"] and rec["candidate_sha256"] and rec["analysis_version"]["sha256"],
                      "evidence: raw hash, candidate hash and analysis version recorded with the run")

                # ------------------------------------------------------------ T-1 STOP CONTROL on every route and mode; T-8 UX-23; T-9 alignment
                routes = ["#/", "#/workbench", "#/candidates", "#/compare", "#/campaign", "#/caps", "#/hw", "#/acquire", "#/analyze"]
                for mode in ("learn", "workbench", "research"):
                    page.evaluate(f"localStorage.setItem('upl-mode', JSON.stringify('{mode}'))")
                    for rt in routes:
                        page.goto(base + rt); page.wait_for_timeout(250)
                        inside = page.evaluate("!!document.querySelector('#dstop').closest('details,dialog,.dnav,.dbench')")
                        check(page.locator("#dstop").is_visible() and not inside, f"T-1 STOP CONTROL visible, not collapsible: {mode} {rt}")
                page.goto(base + "p51"); page.wait_for_selector("header.appbar"); page.wait_for_timeout(600)
                check(page.locator("#dstop").is_visible(), "T-1 STOP CONTROL on the P51 page")
                check(page.locator("#control").is_disabled(), "T-8 UX-23: the superseded control stays disabled")
                check("RF control disabled" in page.locator("header").inner_text(), "P51 header still states RF control is disabled")
                shot(page, "13-p51-in-shell")
                page.goto(base + "guide"); page.wait_for_selector(".practice-banner")
                check(page.locator("#dstrip").inner_text().startswith("PRACTICE"), "Practice runs in the shell, labelled PRACTICE")
                shot(page, "14-practice-in-shell")
                n_before = len(requests); page.reload(); page.wait_for_timeout(800)
                bad = [u for u in requests[n_before:] if "/api/" in u]
                check(not bad, "Practice makes no API request in the shell")
                html = urllib.request.urlopen(base).read().decode()
                check("automatic retune" not in html.lower() and "authorises_automatic_action" not in html, "T-9 no alignment automatic action in the application page")

                # ------------------------------------------------------------ light theme and small screens
                page.evaluate("localStorage.setItem('upl-theme', JSON.stringify('light')); localStorage.setItem('upl-mode', JSON.stringify('workbench'))")
                page.goto(base + "#/workbench"); page.wait_for_selector("[data-stage-panel]"); shot(page, "15-workbench-light")
                for w, h in ((1280, 720), (1366, 768), (1920, 1080), (834, 1112), (390, 844)):
                    page.set_viewport_size({"width": w, "height": h})
                    for rt in ("#/workbench", "#/candidates/ref-RX04", "#/compare", f"#/campaign/{c['id']}"):
                        page.goto(base + rt); page.wait_for_timeout(350)
                        ok = page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
                        check(ok, f"{w}x{h} {rt}: no page-level horizontal overflow")
                        check(page.locator("#dstop").is_visible(), f"T-1 {w}x{h} {rt}: STOP CONTROL visible")
                page.set_viewport_size({"width": 390, "height": 844}); page.goto(base + "#/workbench"); page.wait_for_timeout(400); shot(page, "16-workbench-phone")
                check(not errors, "no JavaScript errors" + ("" if not errors else ": " + "; ".join(errors[:3])))
                br.close()
        finally:
            proc.terminate(); proc.wait(10)
    failed = [m for ok, m in RESULTS if not ok]
    print("\n%d checks, %d failed" % (len(RESULTS), len(failed)))
    for m in failed:
        print("  FAILED:", m)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
