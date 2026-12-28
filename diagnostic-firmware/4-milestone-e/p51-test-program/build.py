#!/usr/bin/env python3
"""Builds the package again from the files in this folder: python build.py OUTDIR. Needs pip and the internet.
With --without-python after OUTDIR it builds the small one, which runs with the computer's own Python.

It fetches CPython (the python.org build from nuget.org) and pyserial, checks both by hash, and packs them with `program/`, `package/` and
the published e3 firmware. The result should have the SHA-256 in SHA256SUMS.txt. Another pip or zlib version can change the packing, but
not the files inside."""
import hashlib
import io
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PYTHON = ("3.13.17", "dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5")
SERIAL = "pyserial==3.5 --hash=sha256:c4451db6ba391ca6ca299fb3ec7bae67a5c55dde170964c7a14ceefec02f2cf0\n"
FIRMWARE = ("e3-final/P51_R2_E3_SUBMITTED_HW_UNVALIDATED_AETR.bin", "22e04745d1647f73c186cbda8ecd6a1efb98f66b64516ce9b9c463ad868cecd0")
UNUSED = ("Lib/site-packages/", "Lib/ensurepip/", "Lib/idlelib/", "Lib/test/", "Lib/tkinter/", "Lib/turtledemo/", "Lib/venv/", "Lib/pydoc_data/", "include/", "libs/", "Scripts/")


def checked(data, want, what):
    if hashlib.sha256(data).hexdigest() != want:
        sys.exit(what + ": the SHA-256 isn't the expected one")
    return data


def folder(path, prefix=""):
    return {prefix + f.relative_to(path).as_posix(): f.read_bytes() for f in path.rglob("*") if f.is_file()}


def python_files():
    address = "https://api.nuget.org/v3-flatcontainer/python/%s/python.%s.nupkg" % (PYTHON[0], PYTHON[0])
    cpython = checked(urllib.request.urlopen(address).read(), PYTHON[1], "CPython")
    files = {}
    with zipfile.ZipFile(io.BytesIO(cpython)) as z:
        for n in z.namelist():
            if n.startswith("tools/") and not n[6:].startswith(UNUSED) and not n.endswith("/"):
                files["python/" + n[6:]] = z.read(n)
    return files


def main():
    out, small = Path(sys.argv[1]), "--without-python" in sys.argv[2:]
    out.mkdir(parents=True, exist_ok=True)
    firmware = checked((HERE.parent / FIRMWARE[0]).read_bytes(), FIRMWARE[1], "firmware")
    program = folder(HERE / "program")
    if not small:
        program.update(python_files())
    with tempfile.TemporaryDirectory() as t:
        req, lib = Path(t) / "requirements.txt", Path(t) / "lib"
        req.write_text(SERIAL)
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-deps", "--no-compile", "--only-binary=:all:",
                        "--require-hashes", "-r", str(req), "--target", str(lib)], check=True)
        serial = {n: d for n, d in folder(lib).items() if not n.startswith("bin/")}
    program.update({n: d for n, d in serial.items() if n.startswith("serial/")} if small else {"python/Lib/site-packages/" + n: d for n, d in serial.items()})

    source = folder(HERE / "package")
    if small:
        source.update(folder(HERE / "package-without-python"))
        program["NOTICE.txt"] = source["NOTICE.txt"]
        program["VERSION.txt"] = program["VERSION.txt"].strip() + b"-needs-python\n"
    files = [("START-HERE.html", source["START-HERE.html"]), ("P51-Test.cmd", source["P51-Test.cmd"]), ("firmware/P51_E3.bin", firmware),
             ("firmware/for-programmers/P51_E3-source.zip", source["P51_E3-source.zip"]), ("firmware/for-programmers/LICENSE.txt", program["LICENSE"])]
    files += [("program/" + n, program[n]) for n in sorted(program, key=lambda n: Path(n).parts)]
    path = out / ("P51-Test-Package-%s.zip" % program["VERSION.txt"].decode().strip())
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in files:
            i = zipfile.ZipInfo("P51-Test/" + n, (2026, 1, 1, 0, 0, 0))
            i.compress_type, i.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(i, data)
    print("%s  %s" % (hashlib.sha256(path.read_bytes()).hexdigest(), path.name))


if __name__ == "__main__":
    main()
