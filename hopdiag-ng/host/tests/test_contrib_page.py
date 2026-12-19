"""Simulated contributor on the built recorder page (tools/build_contrib_page.py): Chromium with a fake Web Serial port
that behaves as a MULTI-Module (USB 1EAF:0004) running XN297Dump and replays real F35 recordings. The contributor
connects, sees the module identified, records each guided step by pressing the page's buttons, makes three mistakes
(bind recorded too late, throttle not moved, elevator moving the throttle's bytes), follows the page's instruction to
record again, and saves. Checked: what the page says after each recording, that the page never writes to the port, that
DTR/RTS are set as the proven tools leave them, and that tools/check_contribution.py re-checks the saved zip with the
Python implementation and agrees with the page on every recording. A second run checks that a HOPDIAG 3.x module
(a transmitting diagnostic) is refused. SIMULATION: no radio, no hardware."""
import os
import subprocess
import sys
import tempfile
import time

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(H)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import eval_capture_check as E  # noqa: E402
import check_contribution as CK  # noqa: E402

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("SKIPPED: playwright not installed"); sys.exit(0)
if not E.available():
    print("SKIPPED: research recordings not in this copy"); sys.exit(0)

fails = 0
def check(c, m):
    global fails
    print(("ok   " if c else "FAIL ") + m); fails += 0 if c else 1

FAKE = r"""
(() => {
  window.__written = []; window.__signals = []; window.__opened = null;
  class FakePort {
    getInfo() { return { usbVendorId: 0x1eaf, usbProductId: 0x0004 }; }
    async open(o) {
      window.__opened = o; const self = this;
      this.readable = new ReadableStream({ start(c) { self.ctrl = c; } });
      this.writable = new WritableStream({ write(ch) { window.__written.push(Array.from(ch)); } });
    }
    async setSignals(s) { window.__signals.push(s); }
    async close() {}
  }
  const port = new FakePort();
  window.__feed = (t) => port.ctrl.enqueue(new TextEncoder().encode(t));
  const fake = { requestPort: async () => port, getPorts: async () => [], addEventListener() {} };
  Object.defineProperty(Navigator.prototype, "serial", { get() { return fake; }, configurable: true });
})();
"""


def feed(page, text, chunk=60000):
    for i in range(0, len(text), chunk):
        page.evaluate("t => window.__feed(t)", text[i:i + chunk])
        page.wait_for_timeout(20)


def record(page, idx, text):
    li = page.locator("#steps > li").nth(idx)
    li.locator(".go").click()
    page.wait_for_timeout(150)
    feed(page, text)
    page.wait_for_timeout(400)
    li.locator(".go").click()                       # Stop
    page.wait_for_function("i => /✓|✗|\\?|nothing received/.test(document.querySelectorAll('#steps > li')[i].querySelector('.live').textContent)", arg=idx)
    return li.locator(".live").inner_text()


with tempfile.TemporaryDirectory() as T:
    html = os.path.join(T, "index.html")
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "build_contrib_page.py"), html], check=True, capture_output=True)
    thr = E.f35("20261003-141518")
    plan = [  # (step index, text, what the page must say)
        (0, E.lines_part(E.f35("20261002-035844"), 0, 0.5), "✓ Good recording"),
        (1, E.drop_before(E.f35("20261002-034930"), "A= 55 08 00 92 14"), "started too late"),
        (1, E.f35("20261002-034930"), "✓ Good recording"),
        (2, E.f35("20261002-032949"), "✓ Saved"),
        (3, E.f35("20261002-033809"), "No movement was seen. Record again and move the throttle"),
        (3, thr, "✓ Good recording"),
        (4, E.f35("20261003-143145"), "✓ Good recording"),
        (5, E.lines_part(thr, 0.5, 1.0), "same control as the throttle. Move only the up/down stick"),
        (5, E.f35("20261003-141227"), "✓ Good recording"),
    ]
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(accept_downloads=True)
        ctx.add_init_script(FAKE)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto("file://" + html)
        check(page.locator("#f-system").input_value() == "xn297", "the page opens on the XN297 toy aircraft system")
        page.click("#b-multi")
        page.wait_for_timeout(200)
        check("Nothing received yet" in page.inner_text("#st-multi"), "connected, nothing printed yet: the page says what to do")
        feed(page, "Protocol selected: 86, sub proto 0, rxnum 0, option 0\n")
        page.wait_for_timeout(200)
        check("select protocol XN297Dump" in page.inner_text("#st-multi"), "another protocol selected: the radio setting is explained")
        feed(page, "Multiprotocol version: 1.3.4.77\nProtocol selected: 63, sub proto 0, rxnum 0, option 0\nXN297 dump, address length=5, bitrate=250K\n")
        page.wait_for_timeout(200)
        check("sending XN297Dump output" in page.inner_text("#st-multi"), "XN297Dump output recognised")
        stx = page.inner_text("#st-multi")
        check("reports version 1.3.4.77, the version of the expected firmware build" in stx and "doesn't prove" in stx
              and "tested" not in stx, "the reported version is named as the expected build's version, not as proof")
        check(page.locator("#f-system").is_disabled(), "the system is fixed while a MULTI module is connected")
        page.fill("#f-aircraft", "SAYZON F35 (simulated contributor)")
        page.fill("#f-radio", "Q X7 + IRX4 Plus")
        for idx, text, want in plan:
            said = record(page, idx, text)
            check(want in said, "step %d: the page says %r" % (idx + 1, said.split("  ", 1)[-1][:110]))
        st = page.inner_text("#st-save")
        check("All required steps are done" in st, "the page reports every required step done: %s" % st)
        with page.expect_download() as dl:
            page.click("#b-save")
        zp = os.path.join(T, "contribution.zip")
        dl.value.save_as(zp)
        if os.environ.get("HDNG_CONTRIB_SAVE"):
            import shutil
            shutil.copy(zp, os.environ["HDNG_CONTRIB_SAVE"])
        check(page.evaluate("window.__written.length") == 0, "the page wrote nothing to the module's port")
        sig = page.evaluate("window.__signals")
        check(sig == [{"dataTerminalReady": True, "requestToSend": True}], "DTR and RTS set on, as pyserial leaves them: %s" % sig)
        check(page.evaluate("window.__opened.baudRate") == 115200, "opened at 115200")
        check(not errors, "no page errors: %s" % errors[:2])

        # another version: shown, never a gate (recording works the same)
        page3 = ctx.new_page()
        page3.goto("file://" + html)
        page3.click("#b-multi")
        page3.wait_for_timeout(150)
        page3.evaluate("t => window.__feed(t)", "Multiprotocol version: 1.3.4.60\nXN297 dump, address length=5, bitrate=250K\n")
        page3.wait_for_timeout(200)
        st3 = page3.inner_text("#st-multi")
        check("reports version 1.3.4.60; the expected firmware build is 1.3.4.77" in st3 and "You can record" in st3,
              "a different reported version is shown without blocking: %s" % st3[:90])
        said = record(page3, 0, E.lines_part(E.f35("20261002-035844"), 0, 0.5))
        check("✓ Good recording" in said, "recording and checking work the same with another reported version")
        # a HOPDIAG 3.x module is refused (it transmits whenever the radio drives it)
        page2 = ctx.new_page()
        page2.goto("file://" + html)
        page2.click("#b-multi")
        page2.wait_for_timeout(150)
        page2.evaluate("t => window.__feed(t)", "H,30000,hopdiag 3.4.1-usb,1*5A\n")
        page2.wait_for_timeout(200)
        check("can't be used for recording" in page2.inner_text("#st-multi"), "HOPDIAG 3.x recognised and refused")
        li = page2.locator("#steps > li").nth(0)
        li.locator(".go").click()
        page2.wait_for_timeout(200)
        check("can't be used" in li.locator(".live").inner_text() and li.locator(".go").inner_text().startswith("Record"),
              "recording does not start with HOPDIAG 3.x")
        b.close()

    res = CK.recheck(CK.read(zp))
    check(res["header"].get("aircraft") == "SAYZON F35 (simulated contributor)", "the aircraft is in the saved file")
    check(res["header"].get("capture-check", "").startswith("hdng-capture-check/2"), "the check version is in the saved file")
    check(res["header"].get("device") == "multi-xn297dump listen-only fw-reported=1.3.4.77", "the firmware version is in the saved file: %s" % res["header"].get("device"))
    check(len(res["rows"]) == 6 and res["agree"], "Python re-checks all %d recordings and agrees with the page: %s" % (
        len(res["rows"]), [(x["step"], x["python"]["verdict"]) for x in res["rows"]]))
    check(res["still_needed"] == [], "nothing still needed: %s" % res["still_needed"])
    sys.path.insert(0, os.path.join(H, "imports"))
    import formats  # noqa: E402
    import zipfile  # noqa: E402
    txt = zipfile.ZipFile(zp).read(zipfile.ZipFile(zp).namelist()[0]).decode("utf-8")
    pz, _ = formats.detect(txt)
    d = pz.parse(txt) if pz else None
    check(pz and pz.name == "mpmv2-sniffer-web" and d["records"] and len([g for g in d["segments"] if "step_segment" not in g]) == 6,
          "the HOPDIAG-NG importer reads the saved file: %s, %d packets in %d steps" % (
              pz.name if pz else None, len(d["records"]) if d else 0, len([g for g in d["segments"] if "step_segment" not in g]) if d else 0))
print("FAILURES: %d" % fails); sys.exit(1 if fails else 0)
