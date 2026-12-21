#!/usr/bin/env python3
"""Screenshot the Concept D prototype (file://, offline). Fails on any JavaScript error.
    python3 shoot.py OUTDIR [--quick]"""
import os, shutil, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
H = Path(__file__).resolve().parent; URL = (H / "index.html").as_uri(); OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
QUICK = "--quick" in sys.argv
exe = os.environ.get("HDNG_CHROMIUM") or shutil.which("google-chrome") or shutil.which("chromium")
# name, query, hash, viewport
SHOTS = [
 ("01-overview", "", "overview", "d"), ("02-workbench-disconnected", "", "workbench", "d"),
 ("03-workbench-connected-caps", "script=connected", "workbench", "d"),
 ("04-workbench-validated", "script=validated", "workbench", "d"), ("05-workbench-applied", "script=applied", "workbench", "d"),
 ("06-workbench-readback-verified", "script=verified", "workbench", "d"), ("07-workbench-readback-mismatch", "script=mismatch", "workbench", "d"),
 ("08-workbench-apply-unanswered", "script=noreply", "workbench", "d"), ("09-workbench-connection-lost", "script=lost", "workbench", "d"),
 ("10-workbench-radio-revoked", "script=txchange", "workbench", "d"), ("11-workbench-r2-logger-only", "script=validated&fw=R2", "workbench", "d"),
 ("12-candidates", "", "candidates", "d"), ("13-candidate-editor-preset", "", "candidates/C-03", "d"),
 ("14-candidate-editor-custom-blocked", "", "candidates/C-05", "d"), ("15-candidate-editor-planned-capability", "fw=P2", "candidates/C-05", "d"),
 ("16-compare", "", "compare", "d"), ("17-live-capture", "script=live", "capture", "d"), ("18-live-capture-optional-instrument", "script=live&optional=1", "capture", "d"),
 ("19-result", "", "runs/R-0002", "d"), ("20-alignment-optional", "preset=research", "alignment", "d"), ("21-state-model", "script=verified&preset=research", "states", "d"),
 ("22-instruments", "script=connected", "hardware", "d"), ("23-firmware", "", "firmware", "d"), ("24-projects", "", "projects", "d"),
 ("25-learn", "preset=learn", "learn", "d"), ("26-workbench-learn-mode", "script=validated&preset=learn", "workbench", "d"),
 ("27-workbench-workbench-mode", "script=verified&preset=workbench", "workbench", "d"),
 ("28-workbench-light", "script=verified&theme=light", "workbench", "d"), ("29-overview-light", "theme=light", "overview", "d"),
 ("30-candidate-editor-light", "theme=light", "candidates/C-05", "d"), ("31-live-capture-light", "script=live&theme=light", "capture", "d"),
 ("32-workbench-tablet", "script=verified", "workbench", "t"), ("33-workbench-phone", "script=verified", "workbench", "p"),
 ("34-editor-phone", "", "candidates/C-03", "p"),
]
if QUICK: SHOTS = [s for s in SHOTS if s[0][:2] in ("02", "06", "07", "14", "17", "25", "28", "33")]
VP = {"d": (1440, 900), "t": (834, 1112), "p": (390, 844)}
errors = []
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=exe, args=["--no-sandbox"])
    for name, q, h, vp in SHOTS:
        ctx = b.new_context(viewport=dict(zip(("width", "height"), VP[vp]))); pg = ctx.new_page()
        pg.on("pageerror", lambda e, n=name: errors.append(f"{n}: {e}"))
        pg.on("console", lambda m, n=name: errors.append(f"{n}: console {m.text}") if m.type == "error" else None)
        pg.goto(f"{URL}?{q}#/{h}"); pg.wait_for_timeout(450)
        pg.screenshot(path=str(OUT / f"{name}.png")); ctx.close()
    b.close()
print(f"{len(list(OUT.glob('*.png')))} screenshots in {OUT}")
if errors: print("JS ERRORS:\n" + "\n".join(errors[:30])); sys.exit(1)
