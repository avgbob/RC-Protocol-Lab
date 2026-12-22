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
    "p51-v13/computer-control-bench", "p51-v13/computer_control_runner.py",
    "p51-v13/control_simulator.py", "p51-v13/control_experiment.py", "p51-v13/contributor_r2_analysis.py",
    # protocol 1 (USBCTL1): model used by the GUI simulator, contract, CLI host tool, bench images (takeover, D5)
    "hopdiag-usb-audit/tools/p51ctl_model.py", "hopdiag-usb-audit/CONTROL_PROTOCOL.md",
    "hopdiag-usb-audit/FIRST_HARDWARE_TEST.md", "hopdiag-usb-audit/HARDWARE_VALIDATION_CHECKLIST.md",
    "hopdiag-usb-audit/host", "hopdiag-usb-audit/HARDWARE_VALIDATION_PLAN.md",
    # current bench images only: c1 (fw/images/ctl-on, 510b8ec1) is SUPERSEDED FOR HARDWARE and stays in the repository
    "hopdiag-usb-audit/fw/images/ctl-on-c2", "hopdiag-usb-audit/fw/images/tfix", "hopdiag-usb-audit/fw/images/variants.json",
    # Concept D Experiment Workbench: the Milestone E interface documents and the independent reference derivation
    # (hopdiag-ng/app/workbench_gui.py imports milestone-e/reference). No Milestone E firmware is packaged.
    "milestone-e/reference", "milestone-e/GUI_BACKEND_INTERFACE.md", "milestone-e/CANDIDATE_SCHEMA.md",
    "milestone-e/FIRMWARE_CAPABILITY_SCHEMA.md", "milestone-e/RUNTIME_CONFIGURATION_CONTRACT.md", "milestone-e/RUNTIME_PARAMETER_INVENTORY.md",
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
For a hardware-free test, create a Collection, open its passive P51 transition study, and run the simulated USB control experiment (protocol 1). It needs the four physical confirmations, applies a preset, confirms it from STATUS and confirms the revert after STOP. Its evidence is explicitly marked SIMULATED. Historical P51 R2 replay is also available.
The P51 live recorder is read-only USB; its COM port opens only after the exact operator confirmation. EdgeTX and aircraft actions remain manual.
The older P51_CTRL_1 computer-control action is shown as unavailable: it is superseded (see p51-v13/computer-control-bench/SUPERSEDED.md).
Protocol 1 bench tools for the first hardware test (aircraft off) are in hopdiag-usb-audit/host (Run-P51CTL.ps1) with the procedure in hopdiag-usb-audit/FIRST_HARDWARE_TEST.md. The USBCTL2 and TFIX1 images in hopdiag-usb-audit/fw/images are BENCH-ONLY and HARDWARE-UNVALIDATED, and not yet cleared for hardware (separate review pending: see HARDWARE_VALIDATION_PLAN.md).
No production firmware is modified. Hardware behavior and Windows execution have not been validated by this Linux build.
To test from a command prompt: Start-RC-Protocol-Lab.cmd --self-test
"""


def build():
    OUT.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="rc_gui_package_") as td:
        stage = Path(td) / "RC-Protocol-Lab-GUI-review"
        stage.mkdir()
        for rel in COPY:
            source, target = ROOT / rel, stage / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target, ignore=IGNORE)
            else:
                shutil.copy2(source, target)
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
                    info = zipfile.ZipInfo(file.relative_to(stage.parent).as_posix(), date_time=(2025, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = 0o644 << 16
                    z.writestr(info, file.read_bytes())
    return OUT


if __name__ == "__main__":
    path = build()
    print(path, path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
