"""Reproducible Linux build of an isolated P51 bench-only image (no hard-coded workstation paths).

Same recipe as build_option_gate_linux.py (Codex, 35b400c), which produced
P51_BENCH_OPTION_GATE_UNVALIDATED_AETR.bin, with the paths made arguments:

  python3 build_bench_reproducible.py --board <.../hardware/STM32F1/1.3.1> \
      --gcc <.../xpack-arm-none-eabi-gcc-8.3.1-1.4/bin> --out <dir> --name <image.bin>

Pinned inputs (checked, build refuses to run otherwise):
  * multi4in1 STM32F1 board package 1.3.1: platform.txt SHA-256 a82b073a... (BUILD_PROVENANCE.json)
    archive package_multi_4in1_stm32_board_v1.3.1.tar.gz SHA-256 1b95420a... (Boards repo index)
  * xPack arm-none-eabi-gcc 8.3.1-1.4 (linux-x64 archive SHA-256 31338c3b...)
  * precompiled board objects in build-base/ (hashes in BUILD_PROVENANCE.json)
The 24-byte MULTI signature is appended exactly as in the Codex Linux builds (do_version.exe is
Windows-only); its content is the one the original Windows build produced.
"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import build_manual as recipe

PLATFORM_SHA = "a82b073acd89b04b3217e531a4fd8a906249b69ad369b8e5bc8238face574323"
SIGNATURE = b"multi-x00001b81-01030477"
FLASH_LIMIT = 120808
OBJECTS = ["board.cpp.o", "boards.cpp.o", "boards_setup.cpp.o", "start.S.o", "start_c.c.o",
           "EEPROM.cpp.o", "flash_stm32.c.o", "SPI.cpp.o", "core.a"]
COMMON = ["-std=gnu++11", "-mcpu=cortex-m3", "-mthumb", "-DF_CPU=72000000L", "-DARDUINO=10819",
          "-DARDUINO_MULTI_STM32_WITH_BOOT=131", "-DARDUINO_ARCH_STM32F1", "-DBOARD_generic_stm32f103c",
          "-DVECT_TAB_ADDR=0x8002000", "-DMCU_STM32F103CB", "-DGENERIC_BOOTLOADER", "-DARDUINO_MULTI_DEBUG",
          "-DSERIAL_USB", "-D__STM32F1__", "-DERROR_LED_PORT=GPIOB", "-DERROR_LED_PIN=1"]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True)
    ap.add_argument("--gcc", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--label", default="BENCH-ONLY UNVALIDATED")
    a = ap.parse_args()
    here = Path(__file__).resolve().parent
    board, gcc, out = Path(a.board).resolve(), Path(a.gcc).resolve(), Path(a.out).resolve()
    assert sha(board / "platform.txt") == PLATFORM_SHA, "board package is not the pinned STM32F1 1.3.1"
    gpp = gcc / "arm-none-eabi-g++"
    version = subprocess.check_output([str(gpp), "--version"], text=True).splitlines()[0]
    assert "8.3.1 20190703" in version and "xPack" in version, version
    base = here / "build-base"
    prov = json.loads((here / "contributor-kit/BUILD_PROVENANCE.json").read_text())
    for name in OBJECTS:
        assert sha(base / name) == prov["pinned_board_objects_sha256"][name], name
    out.mkdir(parents=True, exist_ok=True)
    log = (out / "build.log").open("w")

    def run(args):
        args = [str(x) for x in args]
        log.write("$ " + " ".join(args) + "\n"); log.flush()
        r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        log.write(r.stdout); log.flush()
        if r.returncode:
            raise SystemExit(f"command failed ({r.returncode}): {args[0]}\n{r.stdout}")

    src = here / "buildsrc/Multiprotocol"
    cpp = out / "amalgamated.cpp"
    cpp.write_text(recipe.amalgamate())
    includes = [src, board / "cores/maple", board / "variants/generic_stm32f103c", board / "system/libmaple/include",
                board / "system/libmaple", board / "system/libmaple/stm32f1/include",
                board / "system/libmaple/usb/stm32f1", board / "system/libmaple/usb/usb_lib",
                board / "libraries/SPI/src", board / "libraries/EEPROM"]
    inc = [x for p in includes for x in ("-I", str(p))]
    run([gpp, "-c", "-g", "-Os", "-ffunction-sections", "-fdata-sections", "-nostdlib", "--param",
         "max-inline-insns-single=500", "-fno-rtti", "-fno-exceptions", *COMMON, *inc, cpp, "-o", out / "sketch.o"])
    ld = board / "variants/generic_stm32f103c/ld"
    run([gpp, "-Os", "-Wl,--gc-sections", "-Wl,--defsym,end=_end", "-mcpu=cortex-m3", "-L" + str(ld),
         "-T" + str(ld / "bootloader_20.ld"), "-Wl,-Map," + str(out / "firmware.map"), "-o", out / "firmware.elf",
         "-mthumb", "-Wl,--start-group", out / "sketch.o", *(base / n for n in OBJECTS), "-lm", "-lgcc",
         "-Wl,--end-group"])
    raw = out / "firmware.raw.bin"
    run([gcc / "arm-none-eabi-objcopy", "-O", "binary", out / "firmware.elf", raw])
    image = raw.read_bytes() + SIGNATURE
    assert len(image) <= FLASH_LIMIT, len(image)
    (out / a.name).write_bytes(image)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=here, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--", "buildsrc"], cwd=here, text=True).strip()
    manifest = {
        "label": a.label, "source_commit": commit, "source_tree_clean": not dirty, "binary": a.name,
        "bytes": len(image), "sha256": hashlib.sha256(image).hexdigest(), "signature": SIGNATURE.decode(),
        "signature_method": "append 24-byte MULTI signature to linked raw image (as Codex Linux builds)",
        "compiler": version, "board_package": "multi4in1 STM32F1 1.3.1", "board_platform_sha256": PLATFORM_SHA,
        "linker_script": "variants/generic_stm32f103c/ld/bootloader_20.ld", "flash_limit": FLASH_LIMIT,
        "channel_order": "AETR (_Config.h default, unchanged)",
        "pinned_objects": {n: sha(base / n) for n in OBJECTS},
        "source_files": {p.name: sha(p) for p in sorted(src.iterdir()) if p.name in
                         ("SGF22_nrf24l01.ino", "Multiprotocol.ino", "Multi_Protos.ino", "XN297_EMU.ino",
                          "NRF24l01_SPI.ino", "_MyConfig.h", "_Config.h", "Pins.h", "Multiprotocol.h")},
        "amalgamated_cpp_sha256": sha(cpp), "elf_sha256": sha(out / "firmware.elf"),
        "hardware_validation": "not performed",
    }
    (out / "BENCH_PROVENANCE.json").write_text(json.dumps(manifest, indent=2) + "\n")
    log.close()
    print(json.dumps({"path": str(out / a.name), "bytes": len(image), "sha256": manifest["sha256"]}))


if __name__ == "__main__":
    main()
