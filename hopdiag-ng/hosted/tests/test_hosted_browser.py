#!/usr/bin/env python3
"""Browser test: simulated acquisition, authorization, hosted analysis, visible report.

Fails if Playwright is not installed. It does not skip.
Web Serial is not opened. This is not a hardware test and Docker is not started.
"""

import os
import shutil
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

CONFIRM = "I authorize analysis of this capture"
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def main():
    page_src = open(os.path.join(HOSTED, "..", "app", "ui.html"), encoding="utf-8").read()
    check("getWriter" not in page_src and "port.writable" not in page_src, "the page has no serial write path")
    check("No serial command is sent." in page_src, "the acquire view says it sends no serial command")
    root = tempfile.mkdtemp(prefix="hosted-browser-")
    httpd = server.serve(root, "browser-token", port=0, with_worker=True, timeout_s=60)
    port = httpd.server_address[1]
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto("http://127.0.0.1:%d/#/acquire" % port, wait_until="domcontentloaded")
            page.wait_for_selector("#acqstart")
            check("RF timestamp" in page.inner_text("body"), "the page separates browser clocks from RF time")
            page.locator("#acqstart").click()
            page.wait_for_selector("[data-sha]")
            shown = page.locator("[data-sha]").inner_text()
            check(page.locator("[data-capture='open']").inner_text().startswith("sim"), "simulated acquisition is labeled sim")
            check("fixture" in page.locator("#acqstat").inner_text(), "the simulated capture is labeled a fixture")
            page.locator("#acqconfirm").press_sequentially("please analyze", delay=5)
            page.locator("#acqform button").click()
            page.wait_for_selector("[role='alert']")
            check("explicit authorization" in page.inner_text("body"), "analysis without the authorization sentence is refused in the page")
            page.locator("#acqconfirm").fill("")
            page.locator("#acqconfirm").press_sequentially(CONFIRM, delay=5)
            page.locator("#acqform button").click()
            page.wait_for_selector("[data-result='success']", timeout=30000)
            text = page.locator("#acqout").inner_text()
            check("ANALYZER CROSS-CHECK: PASS" in text, "the hosted report is visible")
            check("Not a successful analysis" not in text, "a passing run is not labelled as a failure")
            check(shown in text and "matches the file" in text, "the visible hash is the original simulated capture")
            check(page.locator("[data-result='failed']").count() == 0, "a passing run has no failure result")
            page.reload(wait_until="domcontentloaded")
            page.wait_for_selector("#acqrecover")
            page.locator("#acqrecover").click()
            page.wait_for_selector("[data-sha]")
            check(page.locator("[data-sha]").inner_text() == shown, "a reloaded page recovers the saved capture bytes")
            browser.close()
    finally:
        httpd.lab.close()
        httpd.shutdown()
        shutil.rmtree(root, ignore_errors=True)
    print("HOSTED BROWSER " + ("PASSED" if fails == 0 else "FAILED"))
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
