#!/usr/bin/env python3
"""The rehearsal of the bench script from the unpacked bench package: emulated, without a module.

    Windows:  py -3 tools\\run_rehearsal.py --out C:\\rehearsal\\script
    Linux:    python3 tools/run_rehearsal.py --out ~/rehearsal/script

It checks every file of the package against SHA256SUMS.txt, unpacks the image's ELF into a temporary folder, runs the bench
script on the emulated image, compares the result with the one the bench kit expects, and deletes the ELF again. It never
opens a port. A REHEARSAL SAYS NOTHING ABOUT THE MODULE: everything it leaves behind says so, in each file's name and in
REHEARSAL-NOT-HARDWARE.txt.

Exit code: 0 the expected rehearsal result, 1 another result, 2 not started (something is missing or altered).
What to run and what to expect is in bench-kit/rehearsal.json (private, like the whole bench kit)."""
import argparse
import datetime
import hashlib
import importlib.metadata
import json
import lzma
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
IMAGE_DIR = ROOT / "hopdiag-usb-audit/fw/images/milestone-e-e3"
IMAGE = IMAGE_DIR / "P51_R2_E3_SUBMITTED_HW_UNVALIDATED_AETR.bin"
IMAGE_SHA256 = "22e04745d1647f73c186cbda8ecd6a1efb98f66b64516ce9b9c463ad868cecd0"
ELF_SHA256 = "79ba372af542b6e259568263d057104124fd260e685e5befd8601b9f3e8cfdb3"
PREFIX = "EMULATED-"
MARK = "REHEARSAL-NOT-HARDWARE.txt"
BANNER = "EMULATED REHEARSAL. NO MODULE, NO PORT, NO RF. THIS IS NOT A HARDWARE RESULT."


class Stop(Exception):
    pass


def sha(data): return hashlib.sha256(data).hexdigest()


def check_package():
    """Every listed file is there and unaltered; nothing unlisted, apart from Python's own caches."""
    sums = ROOT / "SHA256SUMS.txt"
    if not sums.is_file(): raise Stop("SHA256SUMS.txt is missing: start this from the unpacked bench package")
    listed = dict(reversed(line.split("  ", 1)) for line in sums.read_text(encoding="utf-8").splitlines() if line)
    faults = []
    for name, want in listed.items():
        f = ROOT / name
        if not f.is_file(): faults.append("missing: " + name)
        elif sha(f.read_bytes()) != want: faults.append("altered: " + name)
    for f in ROOT.rglob("*"):
        name = f.relative_to(ROOT).as_posix()
        if f.is_file() and name not in listed and name != "SHA256SUMS.txt" and "__pycache__" not in f.parts: faults.append("not part of the package: " + name)
    if faults: raise Stop("this isn't the package as it was built:\n  " + "\n  ".join(faults[:20]))
    if sha(IMAGE.read_bytes()) != IMAGE_SHA256: raise Stop("the image isn't the accepted one")
    return sha(sums.read_bytes())


def check_requirements():
    missing = []
    for name, want in re.findall(r"^([A-Za-z0-9_-]+)==([\w.]+)", (ROOT / "requirements-emulator.txt").read_text(encoding="utf-8"), re.M):
        try: have = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError: have = "not installed"
        if have != want: missing.append(f"{name} {want} is needed ({have})")
    if missing:
        python = "py -3" if os.name == "nt" else "python3"
        raise Stop("; ".join(missing) + f"\n  Install once, with internet:  {python} -m pip install --require-hashes -r requirements-emulator.txt")


def kit():
    f = ROOT / "bench-kit/rehearsal.json"
    if not f.is_file(): raise Stop("bench-kit/rehearsal.json is missing: this package was built without the bench kit")
    k = json.loads(f.read_text(encoding="utf-8"))
    if k.get("format") != "rc-lab-rehearsal/1": raise Stop("bench-kit/rehearsal.json has an unknown format")
    return k


def judge(k, code, result, mandatory):
    """Differences from the expected result; none means the rehearsal went as expected."""
    expected = set(k["not_assessed"]) | (set() if hasattr(os, "openpty") else set(k["not_assessed_without_pseudo_terminal"]))
    diff = []
    if code != k["exit_code"]: diff.append(f"exit code {code}, expected {k['exit_code']}")
    if result is None: return diff + ["the script left no result file"], expected
    steps = {}
    for x in result.get("results", []): steps.setdefault(x["step"], []).append(x["status"])
    if "port" in result or result.get("mode") not in (None, "emulated"): diff.append("the result isn't from the emulated mode")
    if result.get("image_sha256") != IMAGE_SHA256: diff.append("the result names another image")
    for s in sorted(set(mandatory) | set(steps) | expected):
        want = ["NOT_ASSESSED"] if s in expected else ["PASS"]
        if steps.get(s) != want: diff.append(f"{s}: {', '.join(steps.get(s, ['no result']))}, expected {want[0]}")
    return diff, expected


def rehearse(out):
    print(BANNER + "\n", flush=True)
    if out.exists() and (not out.is_dir() or any(out.iterdir())): raise Stop(f"{out} exists already; name a new folder")
    if out == ROOT or out.is_relative_to(ROOT): raise Stop("name a folder outside the package")
    package = check_package(); print("package: every file as listed, one module image, SHA-256 " + IMAGE_SHA256, flush=True)
    check_requirements(); k = kit(); kitdir = ROOT / "bench-kit"
    mandatory = json.loads((kitdir / k["plan"]).read_text(encoding="utf-8"))["mandatory_steps"]
    env = {n: v for n, v in os.environ.items() if n.upper() not in ("NM", "E1_ELF", "C4_ELF", "GCC_BIN") and not n.upper().startswith(("PYTHON", "BENCH_", "RC_LAB_", "WORKBENCH_", "HDNG_", "P51"))}
    out.mkdir(parents=True, exist_ok=True); started = datetime.datetime.now(datetime.timezone.utc)
    (out / MARK).write_text(BANNER + "\nStarted, not finished.\n", encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="rehearsal-") as t:
        elf = Path(t) / "firmware.elf"; data = lzma.decompress((IMAGE_DIR / "firmware.elf.xz").read_bytes())
        if sha(data) != ELF_SHA256: raise Stop("the ELF isn't the accepted one")
        elf.write_bytes(data)
        # C4_ELF: the emulator's test module loads a second firmware for comparisons that the bench script doesn't make.
        # It gets the same ELF, so that the package needs no other image.
        env.update(C4_ELF=str(elf), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1")
        print("the bench script runs on the emulated image ...", flush=True)
        try:
            with open(out / (PREFIX + "console.txt"), "wb") as console:
                code = subprocess.run([sys.executable, "-W", "ignore", str(kitdir / k["script"]), "--image", str(IMAGE), "--elf", str(elf), "--source", str(ROOT),
                                       "--data", str(kitdir / k["data"]), "--logdir", str(out)], env=env, cwd=t, stdin=subprocess.DEVNULL, stdout=console, stderr=subprocess.STDOUT).returncode
        finally:                                                                 # also after Ctrl+C: no file stays unmarked
            for f in sorted(p for p in out.rglob("*") if p.is_file()):
                if f.name != MARK and not f.name.startswith(PREFIX): f.rename(f.with_name(PREFIX + f.name))
    found = out / (PREFIX + k["results"])
    try: result = json.loads(found.read_text(encoding="utf-8"))
    except (OSError, ValueError): result = None
    diff, expected = judge(k, code, result, mandatory); good = not diff
    record = {"format": "rc-lab-rehearsal-result/1", "what": BANNER, "mode": "emulated", "hardware": False, "as_expected": good, "differences": diff, "expected_not_assessed": sorted(expected),
              "script_exit_code": code, "started_utc": started.isoformat(timespec="seconds"), "ended_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
              "package_list_sha256": package, "image_sha256": IMAGE_SHA256, "python": platform.python_version(), "system": platform.platform()}
    (out / (PREFIX + "REHEARSAL-RESULT.json")).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    steps = result.get("results", []) if result else []
    text = [BANNER, "", "REHEARSAL AS EXPECTED (emulated)" if good else "REHEARSAL NOT AS EXPECTED (emulated)"]
    if good:
        text += ["", f"The script's own summary reads \"{result.get('overall')}\" with exit code {code}. In a rehearsal that is right:",
                 "an emulator can't judge these steps, so they read NOT_ASSESSED: " + ", ".join(sorted(expected)) + ".",
                 f"All other steps: PASS ({sum(x['status'] == 'PASS' for x in steps)})."]
    else: text += ["", "Differences:"] + ["  " + d for d in diff] + ["", "Keep the folder, change nothing in the package, and report it."]
    text += ["", "It shows that the package and the script work on this computer. It says nothing about the module, its driver, its",
             f"timing or its radio, and it can't stand in for any step at the bench. {platform.platform()}, Python {platform.python_version()}."]
    (out / MARK).write_text("\n".join(text) + "\n", encoding="utf-8")
    print("\n" + "\n".join(text[2:]) + f"\n\n{BANNER}\nFiles: {out}")
    return 0 if good else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="a new folder for the rehearsal's files, outside the package")
    a = ap.parse_args()
    try: return rehearse(Path(a.out).expanduser().resolve())
    except Stop as e: print("NOT STARTED: " + str(e)); return 2
    except KeyboardInterrupt: print("\nSTOPPED before the end. " + BANNER); return 1


if __name__ == "__main__":
    sys.exit(main())
