#!/usr/bin/env python3
"""Compile the unchanged IRX4 receive source into a new offline build directory.

Uses the existing Multi4in1 board package with an unsigned inspection image by default.
No upload, port detection, signature rewriting, or bootloader changes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from inspect_irx4_image import inspect, compare

ROOT = Path(__file__).resolve().parents[1]
FQBN = "multi4in1:STM32F1:multistm32f103cb:debug_option=native"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspection_hook(platform=sys.platform):
    """Suppress the MultiProtocol-only footer generator, not any device check."""
    if platform == "win32":
        return "recipe.hooks.objcopy.postobjcopy.01.pattern.windows=cmd /c exit 0"
    if platform.startswith("linux"):
        return "recipe.hooks.objcopy.postobjcopy.01.pattern.linux64=/bin/true"
    if platform == "darwin":
        return "recipe.hooks.objcopy.postobjcopy.01.pattern.macosx=/usr/bin/true"
    raise RuntimeError("unsupported build host: " + platform)


def multi_signature(preproc_text, hdrx_version, board="MULTI_STM32_WITH_BOOT"):
    """The MULTI firmware signature as the board core's do_version computes it (multi4in1 STM32F1 1.3.1,
    tools/*/do_version), from the firmwareFlag_ markers that survive preprocessing of THIS source: a flag is present
    only when its capability is compiled in. Channel order: none declared (11111, as do_version without a marker).
    Version: HDRX_VERSION (major.minor.revision, patch 0)."""
    import re
    flag = lambda n: 1 if ("firmwareFlag_" + n) in preproc_text else 0
    if board != "MULTI_STM32_WITH_BOOT":
        raise RuntimeError("signature only for the bootloader layout")
    sub = "000" if flag("MCU_STM32F103CB") else "001" if flag("MCU_STM32F103C8") else "000"
    bits = (sub + str(flag("DEBUG_SERIAL")) + str(flag("MULTI_TELEMETRY")) + str(flag("MULTI_STATUS")) +
            str(flag("INVERT_TELEMETRY")) + str(flag("CHECK_FOR_BOOTLOADER")) + "1" + "11111" + "01")
    m = re.match(r"(\d+)\.(\d+)\.(\d+)", hdrx_version)
    ver = "%02d%02d%02d%02d" % (int(m.group(1)), int(m.group(2)), int(m.group(3)), 0)
    return "multi-x%08x-%s" % (int(bits, 2), ver)


def build(out, cli="arduino-cli", reference=None, unsigned_inspection=True, edgetx=False):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    version = subprocess.check_output([cli, "version"], text=True).strip()
    cores = json.loads(subprocess.check_output([cli, "core", "list", "--format", "json"], text=True))
    if not any(p.get("id") == "multi4in1:STM32F1" and (p.get("installed_version") or p.get("installed")) == "1.3.1" for p in (cores["platforms"] if isinstance(cores, dict) else cores)):
        raise RuntimeError("local Multi4in1 STM32F1 1.3.1 required; install separately")
    sketch = out / "irx4_rx"
    sketch.mkdir()
    sources = {}
    for name in ("irx4_rx.ino", "hdrx.c", "hdrx.h"):
        source = ROOT / "firmware/irx4_rx" / name
        dest = sketch / name
        shutil.copyfile(source, dest)
        sources[name] = sha(source)
        assert sha(dest) == sources[name]
    command = [cli, "compile", "--verbose", "--fqbn", FQBN, "--build-path", str(out / "build")]
    if unsigned_inspection or edgetx:
        # Override only the post-objcopy formatter for a deliberately unsigned
        # inspection image. No flags or signature are synthesized.
        command.extend(["--build-property", inspection_hook()])
    command.append(str(sketch / "irx4_rx.ino"))
    result = subprocess.run(command, capture_output=True, text=True)
    (out / "compile.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode:
        linked = out / "build/irx4_rx.ino.bin"
        failure = {"format": "hdng-offline-irx4-build/1", "source_sha256": sources, "command": command,
                   "returncode": result.returncode, "hardware_validated": False, "flash_authorized": False,
                   "intermediate_image": inspect(linked) if linked.is_file() else None}
        (out / "manifest.json").write_text(json.dumps(failure, indent=2), encoding="utf-8")
        raise RuntimeError("compile or post-build hook failed; see " + str(out / "compile.log"))
    if edgetx:
        import re
        hv = re.search(r'#define HDRX_VERSION "([^"]+)"', (ROOT / "firmware/irx4_rx/hdrx.h").read_text()).group(1)
        preprocessed = subprocess.check_output([cli, "compile", "--preprocess", "--fqbn", FQBN, "--build-path", str(out / "build"), "--build-property", inspection_hook(), str(sketch / "irx4_rx.ino")], text=True)
        sig = multi_signature(preprocessed, hv)
        artifact = out / ("hdng-rx-irx4plus-%s-EDGETX-UNTESTED.bin" % hv)
        artifact.write_bytes((out / "build/irx4_rx.ino.bin").read_bytes() + sig.encode("ascii"))
    else:
        artifact = out / ("hdng-rx-irx4plus-UNSIGNED-INSPECTION-ONLY.bin" if unsigned_inspection else "hdng-rx-irx4plus-UNTESTED.bin")
        shutil.copyfile(out / "build/irx4_rx.ino.bin", artifact)
    inspection = inspect(artifact)
    if unsigned_inspection and not edgetx and inspection["signature"] is not None:
        raise RuntimeError("unexpected MultiProtocol footer on inspection-only image")
    if reference:
        inspection = compare(inspection, inspect(reference))
    report = {"format": "hdng-offline-irx4-build/1", "source_sha256": sources, "arduino_cli": version,
              "board_core": "multi4in1:STM32F1@1.3.1", "command": command, "image": inspection,
              "unsigned_inspection": unsigned_inspection and not edgetx, "edgetx_signature": edgetx,
              "artifact": artifact.name, "artifact_sha256": sha(artifact), "build_host": sys.platform,
              "image_body_sha256": inspection.get("candidate", inspection)["body_sha256"],
              "hardware_tx_enabled": False, "hardware_validated": False, "flash_authorized": False}
    (out / "manifest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    parser.add_argument("--cli", default="arduino-cli")
    parser.add_argument("--reference")
    parser.add_argument("--unsigned-inspection", action="store_true", default=True, help="compile the standalone unsigned inspection image (default)")
    parser.add_argument("--edgetx", action="store_true", help="append the MULTI firmware signature computed from the "
                        "compiled flags, for EdgeTX 'Flash external Multi' (0.3.0 module-bay compatibility layer)")
    args = parser.parse_args()
    print(json.dumps(build(args.out, args.cli, args.reference, args.unsigned_inspection, args.edgetx), indent=2))
