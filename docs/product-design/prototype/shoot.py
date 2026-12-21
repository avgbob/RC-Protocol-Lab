#!/usr/bin/env python3
"""Screenshot the design prototype (file://, offline) for every concept x theme x viewport, plus preset views.
    python3 shoot.py OUTDIR [--quick]
Fails if the page logs a JavaScript error. Needs Playwright and a Chromium-family browser (HDNG_CHROMIUM or google-chrome)."""
import os, shutil, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
QUICK = "--quick" in sys.argv
URL = (HERE / "index.html").as_uri()
VIEWS = ["overview", "projects", "project/P-ALIGN", "inventory", "inventory-grid", "inventory-rel", "device/AC-0001", "workbench",
         "capture", "capture-live", "experiments", "analysis/A048", "evidence", "evidence/F-3", "protocols", "firmware", "assistant", "settings"]
if QUICK: VIEWS = ["overview", "project/P-ALIGN", "capture-live"]
SIZES = [("desktop", 1440, 900), ("tablet", 834, 1112), ("phone", 390, 844)]
exe = os.environ.get("HDNG_CHROMIUM") or shutil.which("google-chrome") or shutil.which("chromium")
errors = []
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=exe, args=["--no-sandbox"])
    def shot(concept, theme, preset, view, size, name):
        tag, w, h = size
        ctx = b.new_context(viewport={"width": w, "height": h}); pg = ctx.new_page()
        pg.on("pageerror", lambda e: errors.append(f"{name}: {e}"))
        v = view.rsplit("-", 1)[0] if view.endswith(("-grid", "-rel", "-live")) else view
        pg.goto(f"{URL}?concept={concept}&theme={theme}&preset={preset}#/{v}")
        pg.wait_for_timeout(250)
        if view == "inventory-grid": pg.click("[data-view=grid]")
        if view == "inventory-rel": pg.click("[data-view=rel]")
        if view == "capture-live":
            pg.click("#caprec"); pg.fill("#typed", "I approve receive-only capture on INS-0001"); pg.click("#tok"); pg.wait_for_timeout(2600)
        if view == "assistant":
            pg.click("[data-q='Why is alignment only conditional?']"); pg.wait_for_timeout(100); pg.click("[data-q='Flash USBCTL3 to RF-0001']")
        pg.wait_for_timeout(150)
        pg.screenshot(path=str(OUT / name))
        ctx.close()
    for c in ("a", "b", "c"):
        for theme in ("light", "dark"):
            for size in SIZES:
                for view in (VIEWS if size[0] == "desktop" else VIEWS[:3] + (["capture-live"] if not QUICK else [])):
                    if theme != ("dark" if c == "a" else "light") and size[0] != "desktop": continue
                    if theme != ("dark" if c == "a" else "light") and view not in ("overview", "project/P-ALIGN", "capture-live", "inventory"): continue
                    shot(c, theme, "research", view, size, f"{c}-{theme}-{size[0]}-{view.replace('/', '_')}.png")
    for preset in ("learn", "workbench", "research"):
        for c in ("a", "b", "c"):
            shot(c, "dark" if c == "a" else "light", preset, "overview", SIZES[0], f"preset-{preset}-{c}-overview.png")
    if not QUICK:
        for preset in ("learn", "workbench"):
            for view in ("capture", "experiments", "analysis/A048"):
                shot("c", "light", preset, view, SIZES[0], f"preset-{preset}-c-{view.replace('/', '_')}.png")
    b.close()
print(f"{len(list(OUT.glob('*.png')))} screenshots in {OUT}")
if errors:
    print("JS ERRORS:\n" + "\n".join(errors[:20])); sys.exit(1)
