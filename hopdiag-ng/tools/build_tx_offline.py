#!/usr/bin/env python3
"""Reproducible offline host build of existing HOPDIAG TX components on Windows.

Requires the local MSVC x64 toolchain and optional local MPM-v2 archive.
Creates a new output directory. No upload, network, or radio commands.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))
import hdprof


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def developer_environment(vcvars, out):
    script = out / "environment.cmd"
    script.write_text('@echo off\ncall "' + str(vcvars) + '" >nul\nif errorlevel 1 exit /b 1\nset\n', encoding="utf-8")
    result = subprocess.run(["cmd.exe", "/d", "/c", str(script)], capture_output=True, check=True, text=True)
    # Do not log the environment, which can contain private credentials.
    return dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line and not line.startswith("="))


def build(out, vcvars, mpmv2=None):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    env = developer_environment(Path(vcvars).resolve(), out)
    compiler = shutil.which("cl.exe", path=next(v for k, v in env.items() if k.lower() == "path"))
    if not compiler:
        raise RuntimeError("MSVC compiler missing from developer environment")
    sources = {}
    commands = []

    def compile_executable(name, files, flags=()):
        arguments = [compiler, "/nologo", "/EHsc", "/O2", "/std:c++17", "/TP", "/DHDNG_HOST", *flags,
                     *map(str, files), "/Fe:" + name]
        run = subprocess.run(arguments, cwd=out, env=env, capture_output=True, text=True)
        (out / (name + ".build.log")).write_text(run.stdout + run.stderr, encoding="utf-8")
        run.check_returncode()
        commands.append(arguments)
        sources.update({str(p): sha(p) for p in files})

    core = ROOT / "firmware/hdng.c"
    compile_executable("unit_host.exe", [ROOT / "sim/unit_host.cpp", core])
    compile_executable("engine_host.exe", [ROOT / "sim/engine_host.cpp", core])
    compile_executable("engine_transparent.exe", [ROOT / "sim/engine_host.cpp", core], ["/DHDNG_TRANSPARENT_TEST"])
    for profile in ("f35_v13", "sgf22_f22", "sgf22_j20"):
        source = ROOT / "profiles" / (profile + ".json")
        blob, _ = hdprof.compile_profile(json.loads(source.read_text(encoding="utf-8")))
        (out / (profile + ".hdp")).write_bytes(blob)
        sources[str(source)] = sha(source)
    sources.update({str(p): sha(p) for p in (ROOT / "firmware/hdng.h", ROOT / "firmware/hd_rf_xn297_mpm.h",
                    ROOT / "sim/xn297_model.h", ROOT / "sim/sticks.h", ROOT / "host/hdprof.py")})
    if mpmv2:
        mpmv2 = Path(mpmv2).resolve()
        frame = mpmv2 / "src/core/frame.c"
        wrapper = ROOT / "host/xn297probe/xn297_probe.c"
        # The unmodified C source uses one GNU population-count builtin. MSVC's
        # intrinsic supplies the same operation; C latest supports its typeof.
        args = [compiler, "/nologo", "/O2", "/std:clatest", "/TC", "/LD", "/FIintrin.h", "/D__builtin_popcount=__popcnt",
                "/I" + str(mpmv2 / "src/core"), "/I" + str(mpmv2 / "tests"), str(wrapper), str(frame),
                "/Fe:libxn297probe.dll", "/link", "/EXPORT:xp_encode", "/EXPORT:xp_probe"]
        run = subprocess.run(args, cwd=out, env=env, capture_output=True, text=True)
        (out / "codec.build.log").write_text(run.stdout + run.stderr, encoding="utf-8")
        run.check_returncode()
        commands.append(args)
        sources.update({str(p): sha(p) for p in (frame, wrapper, mpmv2 / "src/core/frame.h", mpmv2 / "tests/platform.h")})
    artifacts = {p.name: sha(p) for p in sorted(out.iterdir()) if p.suffix in (".exe", ".dll", ".hdp")}
    version = subprocess.run([compiler], cwd=out, env=env, capture_output=True, text=True)
    manifest = {"format": "hdng-offline-build/1", "hardware_tx_enabled": False, "source_sha256": sources,
                "artifacts": artifacts, "commands": commands, "compiler": (version.stdout + version.stderr).splitlines()[:2]}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True)
    ap.add_argument("--vcvars", required=True, help="path to local vcvars64.bat")
    ap.add_argument("--mpmv2", help="local pinned MPM-v2 source directory (optional reference codec)")
    a = ap.parse_args()
    print(json.dumps(build(a.out, a.vcvars, a.mpmv2)["artifacts"], indent=1))
