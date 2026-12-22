#!/usr/bin/env python3
"""End-to-end Workbench tests through the real application UI (hdng_app.py), headless Chromium, offline.

    python3 tools/ux/test_workbench_e2e.py [--shots DIR] [--backend]

Without --backend the Workbench answers from the GUI's labelled conformance fixture (HDNG_WORKBENCH_FIXTURE=1).
With --backend it runs against the mounted Milestone E backend (milestone-e/backend/workbench_http.py) in `emulated`
mode: the complete arbitrary-candidate workflow runs; the fixture-only steps (scenario selectors, injected radio
events, the deliberate bd2_effective contract violation) are listed as not applicable, never counted as passed.
Differences from the documented interface are failures to report (COORDINATION.md), not to patch around.

1. The complete arbitrary-candidate workflow:
   new identity → derived configuration → validate → authorize → apply (computer-initiated bind) → verified effective
   configuration → simulated run → sealed evidence → select another candidate → apply → effective.
2. Failure scenarios: stale response from an earlier connection; disconnect during application; delayed APPLY completion;
   STOP CONTROL during a pending transaction; readback mismatch; firmware capability change after reconnect; radio-side
   revocation; requested identity differing from the effective (radio-bind) identity; lease expiry; missing or incomplete
   diagnostic evidence (preserved R2 captures).

The Workbench answers in fixture mode ("Fixture data, no firmware"). These tests exercise the GUI's handling of the
documented interface; they say nothing about any firmware image, and in particular do not imply that a rejected image
has been corrected. No port is opened, nothing is flashed, nothing transmits."""
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "hopdiag-ng" / "app" / "hdng_app.py"
BACKEND = "--backend" in sys.argv
NA = []
SHOTS = Path(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else None
RESULTS = []


def check(ok, msg):
    RESULTS.append((bool(ok), msg))
    print(("ok   " if ok else "FAIL ") + msg)


def chromium():
    return os.environ.get("HDNG_CHROMIUM") or shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chromium-browser")


def main():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ)
        if BACKEND:
            env.pop("HDNG_WORKBENCH_FIXTURE", None)
            if not (ROOT / "milestone-e/backend/workbench_http.py").exists():
                print("milestone-e/backend/workbench_http.py is not published in this checkout: nothing to run against")
                sys.exit(2)
        else:
            env["HDNG_WORKBENCH_FIXTURE"] = "1"
        proc = subprocess.Popen([sys.executable, str(APP), "--root", d, "--http-port", str(port), "--no-browser", "--stage-policy", "example"], env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{port}/"
        try:
            with sync_playwright() as pw:
                br = pw.chromium.launch(executable_path=chromium(), headless=True, args=["--no-sandbox"])
                page = br.new_context(viewport={"width": 1440, "height": 900}).new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                for _ in range(80):
                    try:
                        page.goto(base); break
                    except Exception:
                        time.sleep(.2)
                page.wait_for_selector("header.appbar")
                page.evaluate("localStorage.setItem('upl-mode', JSON.stringify('research'))"); page.reload(); page.wait_for_selector("header.appbar")
                api = lambda path, method="GET", body=None: page.evaluate(
                    "([p,m,b]) => fetch('/api/'+p,{method:m,headers:authHeaders(),body:b?JSON.stringify(b):undefined}).then(r=>r.json())", [path, method, body])

                def shot(name):
                    if SHOTS:
                        SHOTS.mkdir(parents=True, exist_ok=True); page.screenshot(path=str(SHOTS / f"{name}.png"))

                def wb_goto(stage=None):
                    page.goto(base + "#/workbench"); page.wait_for_selector("[data-stage-panel]")
                    if stage:
                        page.locator(f"[data-stage={stage}]").click(); page.wait_for_selector(f"[data-stage-panel={stage}]")

                def open_session(profile="e1", scen="normal"):
                    wb_goto("open")
                    if BACKEND:
                        page.locator("input[name=wbmode][value=emulated]").check()
                    else:
                        page.locator("[data-stage-panel=open] details summary").click()
                        page.select_option("#fxprof", profile); page.select_option("#fxscen", scen)
                    page.locator("#wbopen").click(); page.wait_for_selector("[data-stage-panel=caps]")

                def arm(lease="90"):
                    page.locator("[data-stage=arm]").click(); page.wait_for_selector("#wbarm")
                    page.locator("#wbarm").click(); page.wait_for_selector("dialog[open]")
                    for b in page.locator("dialog [data-conf]").all():
                        b.check()
                    page.locator("#wblease").fill(lease); page.locator("#wbarmyes").click(); page.wait_for_selector("[data-stage-panel=apply]")

                def pick(cid):
                    page.locator(f"[data-pick='{cid}']").click(); page.wait_for_selector("[data-stage-panel=candidate]")

                def apply(bind=None):
                    page.locator("[data-stage=apply]").click(); page.wait_for_selector("#wbapply")
                    if bind:                               # the panel may be drawn again just after the click: set the bind
                        for _ in range(5):                 # and see it held before applying
                            page.locator("#wbbind").check(); page.locator("#wbbinds").fill(str(bind)); page.wait_for_timeout(250)
                            if page.locator("#wbbind").is_checked() and page.locator("#wbbinds").input_value() == str(bind):
                                break
                    page.locator("#wbapply").click(); page.wait_for_selector("[data-stage-panel=readback]", timeout=15000)

                # ===================================================== 1. complete arbitrary-candidate workflow
                page.goto(base + "#/candidates/new"); page.wait_for_selector("#f-identity\\.id")
                check(page.locator("#csave").inner_text() == "Save candidate", "new arbitrary candidate: blank editor, nothing saved yet")
                page.locator("#f-identity\\.id").fill("0A0012"); page.locator("#f-label").fill("Arbitrary 0A0012, stock grid + listen")
                page.locator("#f-bind\\.a1_count").fill("28"); page.locator("#f-bind\\.grid").check(); page.locator("#f-bind\\.listen").check()
                page.wait_for_timeout(700)
                dtext = page.locator("#cderived").inner_text().replace(" ", "")
                check("550A00124B" in dtext and "21,52,36,68" in dtext, "derived configuration from the reference rule: address 55 0A 00 12 4B, row 3 hops 21,52,36,68")
                check(page.locator("#f-overrides\\.crc").get_attribute("placeholder") == "derived 4B", "override placeholders show the rule's derived values")
                check("valid" in page.locator("#cerrs").inner_text(), "host validation (candidates.py) accepts it")
                shot("e01-new-arbitrary-candidate")
                page.locator("#csave").click(); page.locator("main", has_text="cand-0A0012").first.wait_for()
                cid = re.search(r"cand-0A0012-\d+", page.url).group(0)
                check(cid.startswith("cand-0A0012"), f"candidate saved as {cid}")
                # capability and stage: two results; the app was started with the example policy named explicitly
                page.locator("#cstage [data-stage-check]").wait_for()
                check(page.locator("#cstage [data-capability=valid]").count() == 1 and page.locator("#cstage [data-stage-result=outside]").count() == 1
                      and page.locator("#cstage [data-stage-rule=E-1]").count() == 1 and "Outside Example stage" in page.locator("#cstage").inner_text(),
                      "editor: capability valid, and outside the example stage by rule E-1, as two separate results")
                shot("e13-stage-editor")
                open_session("e1")
                want = "emulated" if BACKEND else "fixture"
                check(page.locator(f"[data-wb-mode={want}]").first.is_visible() and page.locator("[data-wb-mode=hardware]").count() == 0,
                      f"{want} state is labelled as such; nothing claims hardware")
                pick(cid); page.locator("[data-goto=validate]").click(); page.locator("#wbval").click(); page.wait_for_selector("[data-stage-panel=arm]")
                arm("90")
                page.locator(f"[data-stage-badge='{cid}']").wait_for()
                check(page.locator("[data-stage-badge]").count() >= 1, "candidate list: 'outside Example stage' marks candidates outside the loaded policy")
                page.locator("[data-stage=apply]").click(); page.wait_for_selector("#wbapply")
                check(page.locator("#wbstage [data-stage-result=outside]").count() == 1 and not page.locator("#wbapply").is_disabled(),
                      "apply panel shows the stage result, and emulation still lets the candidate apply")
                if page.locator("#wbbind").count():
                    page.locator("#wbbind").check(); page.locator("#wbbinds").fill("10"); page.locator("#wbstage [data-stage-bind='10']").wait_for()
                    check(page.locator("#wbstage [data-stage-rule=E-5]").count() == 1 and page.locator("#wbstage [data-stage-note][data-stage-rule=E-4]").count() == 1
                          and page.locator("#wbstage [data-stage-result=outside]").count() == 1,
                          "bind window 10 s: one result beside Apply, for the candidate with the bind: outside by E-5, with the E-4 note")
                    page.locator("#wbbinds").fill("6"); page.locator("#wbstage [data-stage-bind='6']").wait_for()
                    check(page.locator("#wbstage [data-stage-rule=E-5]").count() == 0, "bind window 6 s: E-5 no longer applies")
                    shot("e14-stage-bind")
                    page.locator("#wbbind").uncheck()
                apply(bind=10)
                check(page.locator("[data-final=effective]").count() == 1, "apply with a computer-initiated bind: effective")
                rr = page.locator("table.reqrep").first.inner_text()
                check("✖" not in rr and "computer-initiated bind" in page.locator("main").inner_text(), "readback verified field by field, bind context bd=1 (computer-initiated)")
                shot("e02-effective-after-computer-bind")
                page.locator("[data-goto=run]").click(); page.wait_for_selector("#wbauth")
                check(page.locator("[data-placeholder-auth]").is_visible(), "the fixture sentence is labelled a placeholder, not operational authorization")
                page.locator("#wbauth").fill(page.locator("#wbsentence").inner_text()); page.locator("#wbstart").click(); page.wait_for_selector("#wbobsadd")
                page.locator("input[name=wbobs][value=control_response]").check(); page.locator("#wbobsval").fill("elevator moved"); page.locator("#wbobsadd").click()
                page.locator("#wbobsn", has_text="1 recorded").wait_for()
                page.locator("#wbstop").click(); page.wait_for_selector("[data-stage-panel=record]")
                rec = page.locator("[data-stage-panel=record]").inner_text()
                check("sealed" in rec and "fixture placeholder, not operational" in rec, "evidence sealed; the authorization is recorded as a non-operational placeholder")
                if not BACKEND:
                    check(page.locator("[data-evidence-incomplete]").count() == 1 and "no diagnostic log" in rec, "missing diagnostic evidence is stated: the fixture has no firmware log")
                else:
                    NA.append("fixture has no firmware log (evidence-incomplete statement)")
                shot("e03-evidence-sealed")
                ev = api("workbench/runs")["runs"][-1]
                check(ev["candidate_id"] == cid and ev["final"] == "effective" and (BACKEND or ev["evidence_complete"] is False),
                      "run record: candidate, effective readback" + ("" if BACKEND else ", evidence marked incomplete"))
                page.locator("#wbnext").click(); page.wait_for_selector("[data-stage-panel=candidate]")
                pick("ref-RX04"); page.locator("[data-goto=validate]").click(); page.locator("#wbval").click(); page.wait_for_selector("[data-stage-panel=arm]")
                apply()
                if page.locator("[data-final=refused]").count() and "BIND_ACTIVE" in page.locator("main").inner_text():
                    # D5: the real firmware keeps a computer bind open for its window while no aircraft answers
                    check(page.locator("[data-bind-wait]").count() == 1, "BIND_ACTIVE: the page says when the bind window ends and that nothing changed")
                    st = api("workbench/state"); left = max(0, (st.get("bind_until_host_ms") or 0) - (st.get("host_ms") or 0))
                    page.wait_for_timeout(left + 1500); apply()
                check(page.locator("[data-final=effective]").count() == 1 and "no bind (flight start)" in page.locator("main").inner_text(),
                      "another candidate applied in the same armed session: effective, flight start (bd=0)")
                shot("e04-second-candidate")
                page.locator("#dstop").click(); page.wait_for_timeout(500)

                # ===================================================== 1b. failure cases needing no fixture selector (CF-18)
                # These run unchanged on the fixture and, with --backend, on the real backend in emulated mode.
                def stop_enabled(timeout_ms=6000):
                    for _ in range(timeout_ms // 100):
                        if not page.locator("#dstop").is_disabled():
                            return True
                        page.wait_for_timeout(100)
                    return False

                # STOP CONTROL around an apply: wherever it lands, control returns to the radio and nothing is offered as effective for a run
                open_session("e1"); pick(cid); arm()
                page.locator("[data-stage=apply]").click(); page.wait_for_selector("#wbapply")
                check(stop_enabled(), "STOP CONTROL is available while the computer owns the module")
                page.locator("#wbapply").click(); page.locator("#dstop").click()
                page.wait_for_timeout(2000)
                st = api("workbench/state"); tx = st.get("transaction") or {}
                check(st["ownership"] == "radio", "STOP CONTROL around an apply: ownership returns to the radio")
                check(tx.get("final") in ("cancelled", "effective", "unknown", None), f"STOP CONTROL around an apply: transaction final is {tx.get('final')!r} (cancelled before the commit point, or committed and then stopped)")
                page.locator("[data-stage=run]").click(); page.wait_for_selector("[data-stage-panel=run]")
                check(page.locator("#wbauth").count() == 0, "after STOP CONTROL no run can start from that transaction")
                page.locator("[data-stage=readback]").click(); page.wait_for_selector("[data-stage-panel=readback]")
                check(page.locator("[data-final=effective]").count() == 0, "after STOP CONTROL the readback is not shown as effective")
                eff_now = (api("workbench/state").get("effective") or {}).get("digest")
                check(eff_now is None or eff_now in page.locator("table.reqrep").first.inner_text(),
                      "after STOP CONTROL the reported column shows the firmware's current configuration (digest %s), not the stopped candidate" % eff_now)
                shot("e12-stop-around-apply")

                # lease expiry
                open_session("e1"); pick(cid); arm("2"); page.wait_for_timeout(2600)
                api("workbench/state"); page.locator("[data-stage=apply]").click(); page.wait_for_timeout(1800)
                st = api("workbench/state")
                check(st["ownership"] == "radio", "lease expiry returns control to the radio")
                check((st.get("revoked") or {}).get("reason") == "REVOKED_LEASE", f"lease expiry reason is REVOKED_LEASE (got {(st.get('revoked') or {}).get('reason')!r})")
                check(page.locator("#wbapply").is_disabled(), "after the lease, Apply is unavailable until a new per-run authorization")
                page.wait_for_timeout(3300)
                check(page.locator("#dstop").is_disabled(), "STOP CONTROL disables itself once the radio owns the module again (nothing to stop; RF off stays in EdgeTX)")

                # radio-side and transport events raised through the C-12 hook, if the backend accepts it
                for ev, reason, banner in (("radio_tx_change", "REVOKED_TX", "revoked"), ("radio_bind", "REVOKED_BIND", "revoked"), ("usb_loss", "REVOKED_USB", "lost")):
                    open_session("e1"); pick(cid); arm(); apply()
                    r = api("workbench/fixture/inject", "POST", {"event": ev})
                    if not r.get("ok"):
                        e = r.get("error") or {}
                        NA.append(f"{ev}: the backend refused the C-12 event hook ({e.get('code')}: {e.get('message')})")
                        page.locator("#dstop").click(); page.wait_for_timeout(300)
                        continue
                    page.locator(f"[data-banner={banner}]").wait_for(timeout=6000)
                    st = api("workbench/state")
                    check(st["ownership"] == "radio" and (st.get("revoked") or {}).get("reason") == reason, f"{ev}: control returns to the radio, reason {reason} (got {(st.get('revoked') or {}).get('reason')!r})")
                    page.locator("[data-stage=readback]").click(); page.wait_for_selector("[data-stage-panel=readback]")
                    check(page.locator("[data-final=effective]").count() == 0, f"{ev}: the earlier readback is no longer shown as effective")
                    if ev == "radio_bind":
                        check((st.get("effective") or {}).get("bind_context") == 2, "radio bind: the reported configuration has bind context 2 (D2)")

                if BACKEND:
                    # D8: capability change on reconnect, raised by opening the other compiled image
                    open_session("e1"); fw1 = (api("workbench/capabilities").get("instrument") or {}).get("fw")
                    r = api("workbench/session/open", "POST", {"mode": "emulated", "image": "c4"})
                    fw2 = (r.get("capabilities") or {}).get("instrument", {}).get("fw") if r.get("ok") else None
                    page.locator("[data-banner=reconnect]", has_text=f"{fw1} → {fw2}").wait_for(timeout=8000)
                    check(r.get("ok") and fw1 != fw2 and f"{fw1} → {fw2}" in page.locator("[data-banner=reconnect]").inner_text(),
                          f"capability change after reconnect is announced ({fw1} → {fw2})")
                    pick(cid); page.locator("[data-stage=apply]").click(); page.wait_for_selector("[data-stage-panel=apply]")
                    check(page.locator("[data-pick='%s'] .st-warn" % cid, has_text="needs firmware").count() == 1 and page.locator("#wbbind").count() == 0,
                          "on the image without runtime candidates the arbitrary candidate needs firmware, and no bind is offered")
                    shot("e15-backend-capability-change")
                    NA.append("fixture-selector cases that cannot happen in emulation (primary session, C-12): stale reply, readback mismatch, delayed APPLY with STOP before the commit point")
                    NA.append("deliberate contract violation, fixture-only by design: bd2_effective")
                else:
                    # ===================================================== 2. failure scenarios
                    # stale response from an earlier connection
                    open_session("e1", "stale"); pick(cid); arm(); apply()
                    check(page.locator("[data-banner=stale]").is_visible() and page.locator("[data-final=effective]").count() == 0,
                          "stale response from an earlier connection is discarded, never shown as effective")
                    shot("e05-stale-discarded")
                    # disconnect during application
                    open_session("e1", "disconnect"); pick(cid); arm(); apply()
                    check(page.locator("[data-final=unknown]").count() == 1 and "CONNECTION_LOST" in page.locator("main").inner_text(), "disconnect during apply: final unknown (CONNECTION_LOST)")
                    check(page.locator("[data-banner=lost]").is_visible(), "connection-lost banner: losing USB does not mean the module stopped")
                    page.locator("[data-stage=arm]").click(); page.wait_for_selector("#wbarm")
                    check(page.locator("#wbarm").is_disabled(), "no arming on a lost connection")
                    shot("e06-disconnect")
                    # delayed APPLY completes
                    open_session("e1", "delayed"); pick(cid); arm(); apply()
                    check(page.locator("[data-final=effective]").count() == 1, "delayed APPLY completion: effective only after the late commit point")
                    # STOP CONTROL during a pending transaction
                    open_session("e1", "delayed"); pick(cid); arm()
                    page.locator("[data-stage=apply]").click(); page.wait_for_selector("#wbapply"); page.locator("#wbapply").click()
                    page.wait_for_selector("[data-pending]")
                    check(page.locator("#wbapply").is_disabled(), "pending: Apply cannot be pressed twice")
                    page.wait_for_timeout(300); page.locator("#dstop").click()
                    page.wait_for_selector("[data-stage-panel=readback]", timeout=15000)
                    check(page.locator("[data-final=cancelled]").count() == 1 and "REVOKED_STOP" in page.locator("main").inner_text(), "STOP CONTROL during a pending transaction: cancelled before the commit point")
                    shot("e07-stop-during-pending")
                    # readback mismatch
                    open_session("e1", "mismatch"); pick(cid); arm(); apply()
                    check(page.locator("[data-final=mismatch]").count() == 1 and page.locator("[data-goto=run]").count() == 0, "readback mismatch: shown and the run is blocked")
                    page.locator("[data-stage=run]").click(); page.wait_for_selector("[data-stage-panel=run]")
                    check(page.locator("#wbauth").count() == 0, "no run can start from a mismatched readback")
                    # firmware capability change after reconnect
                    open_session("e1"); open_session("c4")
                    notice = page.locator("[data-banner=reconnect]")
                    check(notice.count() == 1 and "p51r2e1 → p51r2c4" in notice.inner_text(), "capability change after reconnect is announced (p51r2e1 → p51r2c4)")
                    pick(cid); page.locator("[data-stage=apply]").click(); page.wait_for_selector("[data-stage-panel=apply]")
                    check(page.locator("[data-pick='%s'] .st-warn" % cid, has_text="needs firmware").count() == 1, "the arbitrary candidate is re-evaluated: needs runtime candidates on p51r2c4")
                    check(page.locator("#wbbind").count() == 0, "no computer-initiated bind offered on firmware without it")
                    shot("e08-capability-change")
                    # radio-side revocation during a run
                    open_session("e1"); pick(cid); arm(); apply(); page.locator("[data-goto=run]").click(); page.wait_for_selector("#wbauth")
                    page.locator("#wbauth").fill(page.locator("#wbsentence").inner_text()); page.locator("#wbstart").click(); page.wait_for_selector("#wbobsadd")
                    api("workbench/fixture/inject", "POST", {"event": "radio_tx_change"})
                    page.locator("[data-banner=revoked]").wait_for(timeout=6000)
                    check("REVOKED_TX" in page.locator("[data-banner=revoked]").inner_text(), "radio-side revocation appears without a click (REVOKED_TX)")
                    page.locator("[data-stage=record]").click(); page.wait_for_selector("[data-stage-panel=record]")
                    check(page.locator("[data-run-aborted]").count() == 1, "the run was sealed as aborted by the revocation")
                    # requested identity differs from the effective binding identity (radio bind, D2)
                    open_session("e1"); pick(cid); arm(); apply()
                    api("workbench/fixture/inject", "POST", {"event": "radio_bind"})
                    page.locator("[data-banner=revoked]").wait_for(timeout=6000)
                    b = page.locator("[data-banner=revoked]").inner_text()
                    check("REVOKED_BIND" in b and "not effective" in b and "bd=2" in b, "radio bind: banner says the requested candidate is NOT effective (D2)")
                    page.locator("[data-stage=readback]").click(); page.wait_for_selector("[data-stage-panel=readback]")
                    rr = page.locator("table.reqrep").first.inner_text()
                    check(page.locator("[data-final=revoked]").count() == 1 and "RX00 ✖" in rr and "550800148F ✖" in rr and "2 ✖" in rr,
                          "requested vs reported: the effective identity is the EdgeTX one (src RX00, 55 08 00 14, bd=2), field by field")
                    shot("e09-radio-bind-d2")
                    # CF-13 GUI side: a backend reply that says "effective" with bd=2 breaks the contract; it is still not shown as effective
                    open_session("e1", "bd2_effective"); pick(cid); arm(); apply()
                    check(page.locator("[data-final=effective]").count() == 0 and page.locator("[data-final=not-effective-bd2]").count() == 1,
                          "a response claiming effective with bd=2 is shown NOT EFFECTIVE (radio bind)")
                    page.locator("[data-stage=run]").click(); page.wait_for_selector("[data-stage-panel=run]")
                    check(page.locator("#wbauth").count() == 0, "no run can start from a bd=2 readback")
                    page.locator("#dstop").click(); page.wait_for_timeout(400)
                # missing or incomplete diagnostic evidence (preserved R2 bench captures)
                c = api("collections", "POST", {"name": "evidence gaps", "description": "e2e"})
                none = api("p51/import", "POST", {"collection": c["id"], "fixture": "R2-opt0-20261220-230142"})
                part = api("p51/import", "POST", {"collection": c["id"], "fixture": "R2-bind-load-rx00-20261220-231839"})
                r1 = api(f"campaign/{c['id']}/runs", "POST", {"candidate_id": "ref-RX00", "session_id": none["session"]})["run"]
                check(r1["identity_check"]["verdict"] == "no_ident" and r1["evidence_complete"] is False, "a recording without IDENT: identity cannot be checked, evidence incomplete")
                r2 = api(f"campaign/{c['id']}/runs", "POST", {"candidate_id": "ref-RX00", "session_id": part["session"]})["run"]
                check(r2["identity_check"]["verdict"] == "verified" and not r2["identity_check"]["completeness"]["complete"] and r2["evidence_complete"] is False,
                      "a recording with an unterminated tail: identity verified, recording flagged incomplete")
                ld = api("p51/import", "POST", {"collection": c["id"], "fixture": "R2-load-rx00-20261220-231240"})
                r3 = api(f"campaign/{c['id']}/runs", "POST", {"candidate_id": "ref-RX08", "session_id": ld["session"]})["run"]
                check(r3["identity_check"]["verdict"] == "identity_only" and r3["evidence_complete"] is False,
                      "CF-12: RX08 shares RX00's identity; with no EPOCH naming RX08 the run is identity_only, not verified")
                page.goto(base + f"#/campaign/{c['id']}/{r3['run_id']}"); page.wait_for_selector("[data-identity]")
                check(page.locator("[data-identity=identity_only]").count() == 1 and "receiver number is not" in page.locator("main").inner_text(),
                      "the run page says the identity is confirmed and the receiver number is not")
                shot("e11-identity-only")
                page.goto(base + f"#/campaign/{c['id']}/{r2['run_id']}"); page.locator("h2", has_text="Run " + r2["run_id"]).wait_for(); page.wait_for_selector("[data-completeness]")
                check(page.locator("[data-completeness=incomplete]").count() == 1, "the run page shows the recording as incomplete")
                shot("e10-incomplete-evidence")
                page.goto(base + f"#/campaign/{c['id']}"); page.wait_for_selector("#cqlink")
                check("no ident" in page.locator("main").inner_text() and "incomplete" in page.locator("main").inner_text(), "campaign list marks missing and incomplete evidence")

                # serial stays refused; strip never claims hardware
                check(api("workbench/session/open", "POST", {"mode": "serial"})["error"]["code"] == "HARDWARE_NOT_AUTHORIZED", "serial mode still refused")
                check("HARDWARE-REPORTED" not in page.locator("body").inner_text(), "no view claims hardware-reported state")
                check(not errors, "no JavaScript errors" + ("" if not errors else ": " + "; ".join(errors[:3])))
                br.close()
        finally:
            proc.terminate(); proc.wait(10)
    failed = [m for ok, m in RESULTS if not ok]
    for m in NA:
        print("n/a  " + m)
    print("\n%d checks, %d failed%s" % (len(RESULTS), len(failed), " (backend mode; %d step group(s) not applicable)" % len(NA) if BACKEND else ""))
    for m in failed:
        print("  FAILED:", m)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
