#!/usr/bin/env python3
"""Simulated Web Serial. No physical device is opened and nothing is written."""

import hashlib
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOSTED = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HOSTED)
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/opt/pw-browsers")
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sys.stderr.write("Playwright is not installed. This browser test does not skip.\n")
    sys.exit(1)

import server  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def open_acquire(page, port, caps, mock):
    page.add_init_script(caps)
    page.goto("http://127.0.0.1:%d/#/acquire" % port, wait_until="domcontentloaded")
    page.evaluate(mock)
    page.select_option("#acqkind", "web-serial")
    page.locator("#acqstart").click()


INSTALL = """
Object.defineProperty(Navigator.prototype, 'serial', { configurable: true, get() { return window.__fakeSerial; } });
"""
DENY = INSTALL + """
window.__fakeSerial = { requestPort() { window.__mock = 'deny'; return Promise.reject(new DOMException('denied','NotAllowedError')); } };
"""
STREAM = """
class Reader {
  constructor(){ this.n = 0; }
  async read() {
    this.n += 1;
    window.__mock = 'read';
    if (this.n === 1) return {done:false, value:new Uint8Array([80,65,82,84,73,65,76])};
    while (!window.__more) await new Promise(r => setTimeout(r, 20));
    if (this.n === 2) return {done:false, value:new Uint8Array([72,44,49,44,49,44,120,10])};
    return {done:true, value:undefined};
  }
  async cancel() {}
}
window.__closed = false;
window.__fakeSerial = { requestPort() { window.__mock = 'port'; return Promise.resolve({
  readable:{ getReader(){ return new Reader(); } }, async open(){}, async close(){ window.__closed = true; }
}); } };
""" + INSTALL
FLOOD = """
class Reader {
  constructor(){ this.n = 0; }
  async read() {
    window.__mock = 'flood';
    if (this.n > 6) return {done:true, value:undefined};
    this.n += 1;
    return {done:false, value:new Uint8Array(400)};
  }
  async cancel() {}
}
window.__fakeSerial = { requestPort(){ return Promise.resolve({ readable:{ getReader(){ return new Reader(); } }, async open(){}, async close(){} }); } };
""" + INSTALL
DROP = """
class Reader {
  constructor(){ this.n = 0; }
  async read() {
    this.n += 1;
    if (this.n === 1) return {done:false, value:new Uint8Array([65,66,67])};
    throw new Error('device disconnected');
  }
  async cancel() {}
}
window.__fakeSerial = { requestPort(){ return Promise.resolve({ readable:{ getReader(){ return new Reader(); } }, async open(){}, async close(){} }); } };
""" + INSTALL
LONG = """
class Reader { async read(){ return {done:false, value:new Uint8Array([49])}; } async cancel(){} }
window.__fakeSerial = { requestPort(){ return Promise.resolve({ readable:{ getReader(){ return new Reader(); } }, async open(){}, async close(){} }); } };
""" + INSTALL


def main():
    page_src = open(os.path.join(HOSTED, "..", "app", "ui.html"), encoding="utf-8").read()
    check("getWriter" not in page_src and "port.writable" not in page_src, "the page still has no serial write path")
    check("drops DTR" in page_src, "the page warns that opening a port can drop DTR")
    root = tempfile.mkdtemp(prefix="serial-sim-")
    httpd = server.serve(root, "serial-token", port=0, with_worker=False)
    port = httpd.server_address[1]
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context()

            page = context.new_page()
            open_acquire(page, port, "window.__ACQ_MAX = 1000;", DENY)
            page.wait_for_selector("[role='alert']")
            check(page.evaluate("() => window.__mock") == "deny" and "permission was refused" in page.inner_text("body"),
                  "a refused serial permission opens nothing")

            raw = b"PARTIAL" + b"H,1,1,x\n"
            digest = hashlib.sha256(raw).hexdigest()
            page2 = context.new_page()
            open_acquire(page2, port, "window.__ACQ_MAX = 1000;", STREAM)
            page2.wait_for_function("() => window.__mock === 'read'")
            page2.wait_for_selector("text=not a record")
            check("PARTIAL" not in page2.locator("#acqstat pre").inner_text(),
                  "a line without a newline is not shown as a record")
            page2.evaluate("() => { window.__more = true; }")
            page2.wait_for_function("() => (document.querySelector('[data-sha]')||{}).textContent === %r" % digest)
            text = page2.locator("#acqstat").inner_text()
            check("contributor" in text, "a selected port is labeled as a contributor capture")
            check("RF timestamp" in page2.inner_text("body"), "clocks stay labeled as not RF time")
            check(page2.locator("[data-sha]").inner_text() == digest, "the saved hash is the original joined bytes")
            page2.locator("#acqstop").click()
            page2.wait_for_function("() => window.__closed === true")
            check(page2.evaluate("() => window.__closed") is True, "stop closes the port and does not write")
            page2.evaluate("() => { window.__more = true; }")
            page2.locator("#acqstart").click()
            page2.wait_for_function("() => (document.querySelector('[data-sha]')||{}).textContent === %r" % digest)
            check(page2.locator("[data-sha]").inner_text() == digest, "reconnect reads the mock port again")
            page2.locator("#acqrecover").click()
            page2.wait_for_function("() => (document.querySelector('[data-sha]')||{}).textContent === %r" % digest)
            recovered = page2.locator("[data-sha]").inner_text()
            page2.close()
            page6 = context.new_page()
            page6.goto("http://127.0.0.1:%d/#/acquire" % port, wait_until="domcontentloaded")
            page6.locator("#acqrecover").click()
            page6.wait_for_selector("[data-sha]")
            check(page6.locator("[data-sha]").inner_text() == recovered, "a closed page can recover the IndexedDB buffer")
            page6.close()

            page3 = context.new_page()
            open_acquire(page3, port, "window.__ACQ_MAX = 1000;", FLOOD)
            page3.wait_for_selector("text=backpressure")
            check(page3.evaluate("() => window.__mock") == "flood" and "backpressure" in page3.inner_text("#acqstat"),
                  "a long read pauses instead of growing without a limit")

            page4 = context.new_page()
            open_acquire(page4, port, "window.__ACQ_MAX = 1000;", DROP)
            page4.wait_for_selector("text=disconnected")
            check(page4.locator("[data-sha]").inner_text() == hashlib.sha256(b"ABC").hexdigest(),
                  "a disconnect keeps the bytes already read")
            page4.locator("#acqconfirm").fill("nope")
            page4.locator("#acqform button").click()
            page4.wait_for_selector("text=explicit authorization")
            check("explicit authorization" in page4.inner_text("body"), "submission still requires the exact consent sentence")

            page5 = context.new_page()
            open_acquire(page5, port, "window.__ACQ_MAX_MS = -1;", LONG)
            page5.wait_for_selector("text=duration limit")
            check("duration limit" in page5.inner_text("#acqstat"), "a capture stops at the duration limit")
            browser.close()
    finally:
        httpd.lab.close()
        httpd.shutdown()
    print("SERIAL SIM " + ("PASSED" if fails == 0 else "FAILED"))
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
