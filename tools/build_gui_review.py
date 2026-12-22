#!/usr/bin/env python3
"""Build the package that is unpacked on the bench PC: the app with its Workbench backend, the one accepted module image,
and the emulator. Everything comes from the current source tree.

    python3 tools/build_gui_review.py                                   dist/RC-Protocol-Lab-GUI-review.zip
    python3 tools/build_gui_review.py --bench-kit <folder> --out <zip>  the same, plus a private folder as bench-kit/

The bench kit (bench script, plan file, session files, operator steps) is private. It is copied as it is, never listed
here, and a package with a bench kit can only be written outside this repository.
The accepted image is the only module image in the package: the build fails if any other one gets in."""
from pathlib import Path
import argparse
import hashlib
import io
import lzma
import shutil
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist" / "RC-Protocol-Lab-GUI-review.zip"
IMAGE_DIR = "hopdiag-usb-audit/fw/images/milestone-e-e3"
IMAGE = IMAGE_DIR + "/P51_R2_E3_SUBMITTED_HW_UNVALIDATED_AETR.bin"
IMAGE_SHA256 = "22e04745d1647f73c186cbda8ecd6a1efb98f66b64516ce9b9c463ad868cecd0"
ELF_SHA256 = "79ba372af542b6e259568263d057104124fd260e685e5befd8601b9f3e8cfdb3"
COPY = [
    "hopdiag-ng", "p51-v13/consolidated-build-r2", "p51-v13/contributor-r2-run",
    "p51-v13/r2-research", "p51-v13/contributor-kit/vendor",
    "p51-v13/computer-control-bench", "p51-v13/computer_control_runner.py",
    "p51-v13/control_simulator.py", "p51-v13/control_experiment.py", "p51-v13/contributor_r2_analysis.py",
    "hopdiag-usb-audit/tools/p51ctl_model.py", "hopdiag-usb-audit/CONTROL_PROTOCOL.md",
    # the accepted image with its build record, and its ELF for the emulated mode
    IMAGE, IMAGE_DIR + "/BENCH_PROVENANCE.json", IMAGE_DIR + "/firmware.elf.xz",
    # the Workbench backend, the reference derivation and the documents
    "milestone-e/backend", "milestone-e/reference", "milestone-e/GUI_BACKEND_INTERFACE.md", "milestone-e/EXPERIMENT_INTEGRATION.md",
    "milestone-e/CANDIDATE_SCHEMA.md", "milestone-e/FIRMWARE_CAPABILITY_SCHEMA.md", "milestone-e/RUNTIME_CONFIGURATION_CONTRACT.md",
    "milestone-e/RUNTIME_PARAMETER_INVENTORY.md", "milestone-e/BUILD_AND_VERSIONS.md",
    # the emulator, for the emulated mode and the rehearsal only
    "milestone-e/tests/rf_trace_emu.py", "milestone-e/tests/test_milestone_e.py", "takeover/verification/usbctl3_emu.py", "milestone-e/requirements-emulator.txt",
]
# Other module images and archives that hold one. They stay in the repository.
LEAVE_OUT = [
    "p51-v13/consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin", "p51-v13/consolidated-build-r2/firmware.elf",
    "p51-v13/computer-control-bench/P51_COMPUTER_CONTROL_BENCH_UNVALIDATED_AETR.bin",
    "p51-v13/contributor-r2-run/P51_R2_CONTRIBUTOR_REVIEW.zip", "hopdiag-ng/firmware/irx4_rx/bin",
]
TOOLS = ["evidence_package.py", "run_rehearsal.py"]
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
README = """RC Protocol Lab: bench package

This package authorizes nothing. No flashing, no module control and no RF without the owner's own go-ahead.

THE MODULE IMAGE (there is only one in this package)
  File      {image}
  SHA-256   {sha}
  Identity  fw=p51r2e3
  This image is accepted as software, in emulation. Its file name still reads SUBMITTED and HW_UNVALIDATED: the name was
  kept because the records name it. Nothing in this package has been shown on hardware.

INSTALL (Windows, 64 bit)
  1. Unpack everything into a new, empty folder.
  2. Install Python 3 from python.org. The tests ran with Python {python}, on Linux; nobody has run this package on Windows yet.
  3. Nothing else is needed for the module's real port: the serial library (pyserial 3.5) is included, with its licence, in
     hopdiag-ng\\host\\third_party\\mpmv2_cb6da60\\lib\\pyserial.
  4. Only for the emulated mode and the rehearsal, once, with internet:
       py -3 -m pip install --require-hashes -r requirements-emulator.txt

CHECK
  Every file has its SHA-256 in SHA256SUMS.txt. In PowerShell:  Get-FileHash <file> -Algorithm SHA256
  The image against EdgeTX's own rule (reads the file only):
       py -3 hopdiag-ng\\tools\\edgetx_multi_check.py {image_win}
  The connected module and its COM number (opens no port):       hopdiag-ng\\Check-Hardware.cmd

START
  Start-RC-Protocol-Lab.cmd     opens the page on 127.0.0.1:8765. Options: Start-RC-Protocol-Lab.cmd --help
  Emulated mode: choose "emulated" when you open a session on the Workbench page. It runs the image above, no module.
  The module's real port is refused unless a valid authorization record is loaded. This package holds none{kit_none}.
  Stop the program with Ctrl+C in its window, not with the X.

AFTER A SESSION
  py -3 tools\\evidence_package.py build <the session's folder> --out <name>.zip
  py -3 tools\\evidence_package.py verify <name>.zip            on another computer as well
{kit}"""
KIT = """
THE BENCH KIT
  The folder bench-kit holds the bench script, the plan file, the session files and the operator's steps. It is private:
  don't publish this package or any part of that folder. Its files are listed with their hashes in SHA256SUMS.txt.

REHEARSAL (emulated, no module; needs step 4 of INSTALL)
  py -3 tools\\run_rehearsal.py --out C:\\rehearsal\\script
  It checks the package, runs the bench script on the emulated image and says whether the result is the expected one. The
  script's own summary reads FAIL there, because an emulator can't judge every step; the command explains which ones.
  A rehearsal is never a hardware result. Its files say so in their names.
"""
README_VARIANT = {False: ("", ""), True: (" of its own outside bench-kit", KIT)}


def sha(b): return hashlib.sha256(b).hexdigest()


def module_images(name, data, depth=0):
    """Names of module images in one file: a MULTI signature at the end, an ELF, a raw .bin of real size, or any of these
    inside an archive."""
    low = name.lower(); found = []
    if data[-24:-17] in (b"multi-x", b"multi-s") or data[:4] == b"\x7fELF" or (low.endswith((".bin", ".hex", ".uf2", ".dfu")) and len(data) > 4096):
        found.append(name)
    elif low.endswith(".xz"):
        try: found += [name] if lzma.decompress(data)[:4] == b"\x7fELF" else []
        except lzma.LZMAError: pass
    elif data[:4] == b"PK\x03\x04" and depth < 3:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for i in z.infolist(): found += [f"{name}!{x}" for x in module_images(i.filename, z.read(i), depth + 1)]
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError): found.append(name + " (unreadable archive)")
    return found


def build(out=OUT, kit=None):
    out = Path(out).resolve()
    if kit is not None:
        kit = Path(kit).resolve()
        if not kit.is_dir() or not any(kit.iterdir()): raise SystemExit(f"no bench kit in {kit}")
        if out.is_relative_to(ROOT): raise SystemExit("a package with a bench kit is private and is never written into this repository: name another --out")
    if sha((ROOT / IMAGE).read_bytes()) != IMAGE_SHA256: raise SystemExit("the image is not the accepted one")
    if sha(lzma.decompress((ROOT / IMAGE_DIR / "firmware.elf.xz").read_bytes())) != ELF_SHA256: raise SystemExit("the ELF is not the accepted one")
    out.parent.mkdir(parents=True, exist_ok=True)
    top = "RC-Protocol-Lab-GUI-review" if kit is None else "RC-Protocol-Lab-bench"
    with tempfile.TemporaryDirectory(prefix="rc_gui_package_") as td:
        stage = Path(td) / top
        stage.mkdir()
        for rel in COPY:
            source, target = ROOT / rel, stage / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target, ignore=IGNORE)
            else:
                shutil.copy2(source, target)
        for rel in LEAVE_OUT:
            p = stage / rel
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        (stage / "tools").mkdir(exist_ok=True)
        for name in TOOLS: shutil.copy2(ROOT / "tools" / name, stage / "tools" / name)
        shutil.copy2(ROOT / "milestone-e/requirements-emulator.txt", stage / "requirements-emulator.txt")
        if kit is not None: shutil.copytree(kit, stage / "bench-kit", ignore=IGNORE)
        none, text = README_VARIANT[kit is not None]
        (stage / "Start-RC-Protocol-Lab.cmd").write_text(LAUNCH, encoding="utf-8", newline="\r\n")
        (stage / "README.txt").write_text(README.format(image=IMAGE, image_win=IMAGE.replace("/", "\\"), sha=IMAGE_SHA256, python="3.13",
                                                        kit_none=none, kit=text), encoding="utf-8", newline="\r\n")
        files = sorted(f for f in stage.rglob("*") if f.is_file()); found = []
        for f in files: found += module_images(f.relative_to(stage).as_posix(), f.read_bytes())
        allowed = {IMAGE, IMAGE_DIR + "/firmware.elf.xz"}
        if set(found) != allowed: raise SystemExit("module images in the package differ from the accepted one: " + ", ".join(sorted(set(found) ^ allowed)))
        sums = [f"{sha(f.read_bytes())}  {f.relative_to(stage).as_posix()}" for f in files]
        (stage / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8", newline="\n")
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for file in sorted(stage.rglob("*")):
                if file.is_file():
                    info = zipfile.ZipInfo(file.relative_to(stage.parent).as_posix(), date_time=(2025, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = 0o644 << 16
                    z.writestr(info, file.read_bytes())
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bench-kit", help="private folder to add as bench-kit/"); ap.add_argument("--out", help="where to write the package")
    a = ap.parse_args()
    if a.bench_kit and not a.out: ap.error("--bench-kit needs --out, outside this repository")
    path = build(a.out or OUT, a.bench_kit)
    print(path, path.stat().st_size, sha(path.read_bytes()))
