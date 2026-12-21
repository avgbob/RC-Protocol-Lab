#!/usr/bin/env python3
"""Optional Chromium smoke test against the real local HTTP app."""
from pathlib import Path
import os
import shutil
import socket
import subprocess
import tempfile
import time

from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("HDNG_TEST_ROOT", Path(__file__).resolve().parents[1])).resolve()


def chromium_path():
    """HDNG_CHROMIUM overrides; otherwise the first Chromium/Chrome found (Linux, macOS, Windows)."""
    env = os.environ.get("HDNG_CHROMIUM")
    if env:
        return env
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome", "msedge"):
        found = shutil.which(name)
        if found:
            return found
    for cand in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                 r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                 "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        if Path(cand).exists():
            return cand
    return None  # fall back to Playwright's own bundled browser


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    port = free_port()
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ, PYTHONHASHSEED="0")
        proc = subprocess.Popen(["python3", str(ROOT / "hopdiag-ng/app/hdng_app.py"),
                                 "--root", d, "--http-port", str(port), "--no-browser"], env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=chromium_path(), headless=True,
                                             args=["--no-sandbox"])
                page = browser.new_page(viewport={"width": 1440, "height": 1000})
                url = f"http://127.0.0.1:{port}/"
                for _ in range(40):
                    try:
                        page.goto(url, timeout=1000)
                        break
                    except Exception:
                        time.sleep(.1)
                page.locator("#nn").fill("P51 browser replay")
                page.locator("#newc button").click()
                page.get_by_role("link", name="P51 A1-to-control passive transition study").click()
                page.get_by_text("Repetitions are totals across both power-on orders.").wait_for()
                assert page.get_by_text("three of four operational channels", exact=False).count() >= 1
                assert page.locator("#exsecondary").is_visible()
                for box in ("#simP", "#simM", "#simR", "#simF"):
                    page.locator(box).check()
                page.locator("#simconfirm").fill("I authorize a simulated aircraft-off A0 experiment")
                page.get_by_role("button", name="Run simulation").click()
                page.locator("#simstate").get_by_text("Evidence archive:").wait_for(timeout=12000)
                assert "SIMULATED" in page.locator("#simstate").inner_text()
                assert "review_before_hardware" in page.locator("#simstate").inner_text()
                assert "Apply state: confirmed" in page.locator("#simstate").inner_text()   # BR-3: readback-confirmed, not just acknowledged
                page.get_by_role("link", name="Collections").first.click()
                page.get_by_role("link", name="P51 browser replay").click()
                page.get_by_role("link", name="P51 R2 workflow").click()
                page.locator('button[data-step="D1"][data-action="start"]').click()
                page.locator('button[data-step="D1"][data-action="pause"]').wait_for()
                page.locator('button[data-step="D1"][data-action="pause"]').click()
                page.locator('button[data-step="D1"][data-action="resume"]').wait_for()
                page.locator('button[data-step="D1"][data-action="resume"]').click()
                page.locator("#fixture").select_option("R2-startup-rx07-20261220-230900")
                page.locator("#import").click()
                page.locator("#results").wait_for(state="visible", timeout=15000)
                assert "81 records" in page.locator("#summary").inner_text()
                out = ROOT / "docs" / "screenshots" / "p51-replay.png"
                out.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(out), full_page=True)
                print("browser replay PASSED", out)
                browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    main()
