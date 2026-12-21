#!/usr/bin/env python3
"""Browser test: choose a file, type the authorization, submit, and read the report.

Playwright drives the unified page. set_input_files is the file input the operator uses.
This test fails if Playwright is not installed. It does not skip.
No serial port is opened. Docker is not started. This is not a hardware test.
"""

import hashlib
import os
import sys
import tempfile

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/opt/pw-browsers")

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sys.stderr.write("Playwright is not installed. This browser test does not skip.\n")
    sys.exit(1)

import test_hopdiag_log_analyze as lab

CONFIRM = lab.CONFIRM
PORT = 8803
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def submit(page, path, authorization):
    page.evaluate("() => { const node = document.querySelector('#haout'); if (node) node.innerHTML = ''; }")
    page.set_input_files("#haf", path)
    field = page.locator("#hac")
    field.fill("")
    field.press_sequentially(authorization, delay=5)
    page.locator("#ha button").click()


def main():
    trial = os.path.join(lab.DATA, "hopdiag_one_trial.lines")
    trial_sha = hashlib.sha256(open(trial, "rb").read()).hexdigest()
    folder = tempfile.mkdtemp(prefix="hdng-browser-")
    bad = os.path.join(folder, "bad-trial.lines")
    raw = os.path.join(folder, "capture.raw")
    body = open(trial, "rb").read()
    flipped = bytearray(body)
    flipped[flipped.find(b"*52")] = ord("0")
    open(bad, "wb").write(bytes(flipped))
    open(raw, "wb").write(b"\x00\x01\xffraw-evidence")

    root = tempfile.mkdtemp(prefix="hdng-browser-root-")
    proc, _token, _page = lab.start(PORT, root)
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except Exception as exc:
                sys.stderr.write("Playwright could not launch Chromium (%s). This browser test does not skip.\n" % exc)
                return 1
            page = browser.new_page()
            page.goto("http://127.0.0.1:%d/#/analyze" % PORT, wait_until="domcontentloaded")
            page.wait_for_selector("#haf", timeout=15000)
            check("Localhost Python, not a hosted site." in page.locator("main").inner_text(),
                  "the open page says this is localhost Python")

            submit(page, trial, CONFIRM)
            page.wait_for_selector('[data-result="success"]', timeout=30000)
            out = page.locator("#haout").inner_text()
            check(page.locator('[data-result="success"]').count() == 1, "a passing run renders one success result")
            check(page.locator('[data-result="failed"]').count() == 0, "a passing run does not render a failure result")
            check("Not a successful analysis." not in out, "a passing run is not labelled as a failure")
            check("ANALYZER CROSS-CHECK: PASS" in out, "the visible report contains the passing cross-check")
            check(trial_sha in out and "matches the file" in out, "the visible hash is the original file and matches it")
            check("hopdiag/3.1/tools/hopdiag_host/f35hd_analyze.py" in out, "the visible tool is the 3.1 analyzer")

            submit(page, bad, CONFIRM)
            page.wait_for_selector('[data-result="failed"]', timeout=30000)
            failed = page.locator("#haout").inner_text()
            check(page.locator('[data-result="success"]').count() == 0, "a nonzero analyzer exit has no success result")
            check("Not a successful analysis." in failed, "a nonzero analyzer exit is visibly not a successful analysis")
            check("ANALYZER CROSS-CHECK: FAIL" in failed, "the failed report is visible under that label")
            check("matches the file" not in failed, "a failed run does not show the success hash badge")

            submit(page, raw, CONFIRM)
            page.wait_for_selector('[data-result="failed"]', timeout=15000)
            binary = page.locator("#haout").inner_text()
            check("binary" in binary and page.locator('[data-result="success"]').count() == 0,
                  "a binary .raw file is refused in the page and is not a success")

            submit(page, trial, "please analyze")
            page.wait_for_selector('[data-result="failed"]', timeout=15000)
            denied = page.locator("#haout").inner_text()
            check("explicit authorization" in denied and page.locator('[data-result="success"]').count() == 0,
                  "submitting without the authorization sentence is refused in the page")
            browser.close()
    finally:
        lab.stop(proc)
    print("HOPDIAG BROWSER " + ("PASSED" if fails == 0 else "FAILED"))
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
