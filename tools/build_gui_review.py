#!/usr/bin/env python3
"""Build an offline Windows review ZIP from the current source tree."""
from pathlib import Path
import hashlib
import shutil
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist" / "RC-Protocol-Lab-GUI-review.zip"
COPY = [
    "hopdiag-ng", "p51-v13/consolidated-build-r2", "p51-v13/contributor-r2-run",
    "p51-v13/r2-research", "p51-v13/contributor-kit/vendor",
]
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")
LAUNCH = """@echo off
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 hopdiag-ng\\app\\hdng_app.py %*
) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Python 3 is required. Install Python 3 from python.org, then run this launcher again.
    pause
    exit /b 1
  )
  python hopdiag-ng\\app\\hdng_app.py %*
)
if errorlevel 1 pause
"""
README = """RC Protocol Lab GUI — review build

Double-click Start-RC-Protocol-Lab.cmd. The browser opens locally on 127.0.0.1:8765.
Python 3 is required; the application and bundled pyserial need no pip installation.
For a hardware-free test, create a Collection and use the P51 R2 workflow's historical replay, or choose the simulated transmitter on the Collections page.
The P51 live recorder is read-only USB; its COM port opens only after the exact operator confirmation. EdgeTX and aircraft actions remain manual.
No production firmware is modified. Hardware behavior and Windows execution have not been validated by this Linux build.
To test from a command prompt: Start-RC-Protocol-Lab.cmd --self-test
"""


def build():
    OUT.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="rc_gui_package_") as td:
        stage = Path(td) / "RC-Protocol-Lab-GUI-review"
        stage.mkdir()
        for rel in COPY:
            shutil.copytree(ROOT / rel, stage / rel, ignore=IGNORE)
        (stage / "Start-RC-Protocol-Lab.cmd").write_text(LAUNCH, encoding="utf-8", newline="\r\n")
        (stage / "README.txt").write_text(README, encoding="utf-8")
        sums = []
        for file in sorted(stage.rglob("*")):
            if file.is_file():
                sums.append(f"{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.relative_to(stage).as_posix()}")
        (stage / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
        with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
            for file in sorted(stage.rglob("*")):
                if file.is_file():
                    z.write(file, file.relative_to(stage.parent))
    return OUT


if __name__ == "__main__":
    path = build()
    print(path, path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
