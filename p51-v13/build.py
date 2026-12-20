#!/usr/bin/env python3
"""Build isolated V13 P-51 diagnostics with the official Multi STM32 signature."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
COMMIT = "6a9cb5a7d3ac3492a857e80bd26a43d5c197c3c3"
FQBN = "multi4in1:STM32F1:multistm32f103cb:debug_option=native"
VARIANTS = {
    "stock-handshake": ("P51_STOCK_A0_CONTINUE",),
    "generated": (),
    "stock-id": ("P51_STOCK_ID",),
    "confirm-listen": ("P51_CONFIRM_LISTEN",),
}


def build(checkout: Path, board: Path, variant: str):
    work = HERE / "buildsrc" / variant
    sketch = work / "Multiprotocol"
    out = HERE / "buildout" / variant
    dist = HERE / "dist"
    if work.exists():
        shutil.rmtree(work)
    sketch.mkdir(parents=True)
    archive = subprocess.run(
        ["git", "-c", f"safe.directory={checkout.as_posix()}", "-C", str(checkout),
         "archive", "--format=zip", COMMIT], check=True, stdout=subprocess.PIPE).stdout
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for name in z.namelist():
            if name.startswith("Multiprotocol/") and not name.endswith("/"):
                target = work / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(name))
    original = sketch / "SGF22_nrf24l01.ino"
    base_hash = hashlib.sha256(original.read_bytes()).hexdigest()
    assert base_hash == "06c733b44d47b2b570e577d1aa54e8cd7cb23cadf0ac01a3b30f2da70d3a0692"
    original.write_bytes((HERE / "SGF22_nrf24l01.ino").read_bytes())
    config = sketch / "_Config.h"
    s = config.read_text()
    s, n = re.subn(r"(?m)^#define (AETR|RETA|TAER|ETAR)\s*$", "#define AETR", s)
    assert n == 1
    s, n = re.subn(r"(?m)^\s*(?://\s*)?#define USE_MY_CONFIG\b[^\n]*", "#define USE_MY_CONFIG", s)
    assert n == 1
    config.write_text(s)
    flags = ["#define MULTI_AIR", "#undef ENABLE_PPM", "#define P51_DIAG_USB"]
    archived_undef = HERE.parent / "hopdiag" / "3.4.1" / "tools" / "hopdiag_build" / "undef_protocols.txt"
    flags += ["#undef " + name for name in archived_undef.read_text().splitlines()
              if name not in ("BAYANG_NRF24L01_INO", "SGF22_NRF24L01_INO")]
    flags += ["#define " + f for f in VARIANTS[variant]]
    flags += ["#undef debug", "#undef debugln", "#undef debug_time", "#undef debugln_time",
              "#define debug(...) { }", "#define debugln(...) { }",
              "#define debug_time(...) { }", "#define debugln_time(...) { }"]
    (sketch / "_MyConfig.h").write_text("\n".join(flags) + "\n")
    if out.exists():
        shutil.rmtree(out)
    cmd = ["arduino-cli", "compile", "--fqbn", FQBN, "--build-path", str(out), str(sketch)]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    log = (result.stdout + result.stderr).decode(errors="replace")
    # Arduino CLI 1.x omits the preprocessor artifact required by this board package's
    # do_version hook. Compilation/link/objcopy finish, then the old hook exits 255.
    binary = out / "Multiprotocol.ino.bin"
    elf = out / "Multiprotocol.ino.elf"
    if not binary.exists() or not elf.exists():
        raise RuntimeError(log[-8000:])
    gcc = board.parents[2] / "tools" / "xpack-arm-none-eabi-gcc" / "8.3.1-1.4" / "bin" / "arm-none-eabi-g++.exe"
    includes = [sketch, board / "cores" / "maple", board / "variants" / "generic_stm32f103c",
                board / "system" / "libmaple", board / "system" / "libmaple" / "include",
                board / "system" / "libmaple" / "stm32f1" / "include",
                board / "system" / "libmaple" / "usb" / "stm32f1",
                board / "system" / "libmaple" / "usb" / "usb_lib",
                board / "libraries" / "SPI" / "src", board / "libraries" / "EEPROM"]
    prep_cmd = [str(gcc), "-E", "-x", "c++", "-std=gnu++11", "-DARDUINO=10607",
                "-DARDUINO_MULTI_STM32_WITH_BOOT=131", "-DARDUINO_ARCH_STM32F1",
                "-DSERIAL_USB", "-DGENERIC_BOOTLOADER", "-DARDUINO_MULTI_DEBUG",
                "-DMCU_STM32F103CB", "-D__STM32F1__"]
    for directory in includes:
        prep_cmd += ["-I", str(directory)]
    prep_cmd.append(str(out / "sketch" / "Multiprotocol.ino.cpp"))
    prep = subprocess.run(prep_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if prep.returncode:
        raise RuntimeError(prep.stderr.decode(errors="replace")[-5000:])
    preproc = out / "preproc" / "ctags_target_for_gcc_minus_e.cpp"
    preproc.parent.mkdir(parents=True, exist_ok=True)
    preproc.write_bytes(prep.stdout)
    do_version = board / "tools" / "win" / "do_version.exe"
    subprocess.run([str(do_version), str(out), "Multiprotocol.ino", str(sketch),
                    "MULTI_STM32_WITH_BOOT=131"], check=True)
    data = binary.read_bytes()
    assert re.fullmatch(rb"multi-x[0-9a-f]{8}-[0-9]{8}", data[-24:]), data[-24:]
    assert data[-24:] == b"multi-x00001b81-01030477", data[-24:]
    assert len(data) < 131072
    dist.mkdir(exist_ok=True)
    target = dist / f"P51_V13_{variant.upper().replace('-', '_')}_AETR.bin"
    shutil.copyfile(binary, target)
    manifest = {"variant": variant, "v13_commit": COMMIT, "source_sha256": base_hash,
                "diagnostic_sha256": hashlib.sha256(original.read_bytes()).hexdigest(),
                "fqbn": FQBN, "signature": data[-24:].decode(), "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(), "board_package": str(board)}
    (dist / f"{variant}.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(target, manifest["sha256"], manifest["signature"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("variant", choices=VARIANTS)
    ap.add_argument("--checkout", type=Path, required=True, help="local checkout containing the V13 commit")
    ap.add_argument("--board", type=Path, required=True, help="multi4in1 STM32F1 1.3.1 board package")
    args = ap.parse_args()
    build(args.checkout.resolve(), args.board.resolve(), args.variant)
