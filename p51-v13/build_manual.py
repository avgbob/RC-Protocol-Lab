"""Rebuild the isolated P51 image from the pinned V13 sketch and board objects.

Usage: python build_manual.py C:/path/to/multi4in1/hardware/STM32F1/1.3.1
The matching xPack ARM GCC 8.3.1-1.4 must be installed alongside the board.
"""
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SRC = HERE / "buildsrc/Multiprotocol"
BASE = HERE / "build-base"
OUT = HERE / "buildout/manual"
BOARD = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path.home() / "AppData/Local/Arduino15/packages/multi4in1/hardware/STM32F1/1.3.1"
GCC = BOARD.parents[2] / "tools/xpack-arm-none-eabi-gcc/8.3.1-1.4/bin"


def run(argv):
    subprocess.run([str(x) for x in argv], check=True)


import re

# --- Source-fidelity amalgamation (R2) --------------------------------------------------------
# The template is the Arduino-generated amalgamation of the STOCK sketch.  It is used only for
# its preamble and its generated prototype block; every .ino section is taken verbatim from
# buildsrc.  verify_translation_unit() proves that and is enforced on every faithful build.
SECTION = re.compile(r'^#line 1 "(?P<path>[^"\n]*\\\\(?P<name>[^\\\\"\n]+\.ino))"$', re.M)
LINE_DIRECTIVE = re.compile(r'^#line \d+ "[^"\n]+"$')
PROTOTYPE = re.compile(r'^[A-Za-z_][\w \t\*&:,<>\[\]]*\([^;{}()]*\)\s*;$')


def _template_parts():
    t = (BASE / "stock-id-template.cpp").read_text()
    marks = list(SECTION.finditer(t))
    sections = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(t)
        sections.append((m["name"], m.group(0), t[m.end() + 1:end]))
    return t[:marks[0].start()], sections


def _prototype_block(body):
    """The Arduino-generated prototype block embedded in the template's Multiprotocol.ino section.

    Returns (src_line_index_of_insertion, block_lines).  The block is a run of
    '#line N "file"' / single-prototype pairs closed by '#line K "Multiprotocol.ino"', after which
    the sketch resumes at its own line K."""
    lines = body.split("\n")
    start = next(i for i, l in enumerate(lines) if LINE_DIRECTIVE.match(l))
    i = start
    while LINE_DIRECTIVE.match(lines[i]) and i + 1 < len(lines) and PROTOTYPE.match(lines[i + 1]):
        i += 2
    closing = lines[i]
    m = re.match(r'^#line (\d+) "[^"\n]*\\\\Multiprotocol\.ino"$', closing)
    if not m or int(m[1]) != start + 1:
        raise SystemExit(f"template prototype block not recognised (closing line {closing!r})")
    return start, lines[start:i + 1]


def amalgamate():
    """Faithful amalgamation: every compiled .ino section is the buildsrc file, byte for byte."""
    preamble, sections = _template_parts()
    out = [preamble]
    for name, marker, body in sections:
        src = (SRC / name).read_text()
        if name == "Multiprotocol.ino":
            at, block = _prototype_block(body)
            tmpl_prefix = body.split("\n")[:at]
            src_lines = src.split("\n")
            if src_lines[:at] != tmpl_prefix:
                raise SystemExit("Multiprotocol.ino changed above the generated prototype block; regenerate the template")
            src = "\n".join(src_lines[:at] + block + src_lines[at:])
        out.append(marker + "\n" + src + "\n")
    cpp = "".join(out)
    report = verify_translation_unit(cpp)
    if not report["faithful"]:
        raise SystemExit("translation unit is not faithful to buildsrc: " + repr(report["mismatched"]))
    return cpp


def verify_translation_unit(cpp, src_dir=None):
    """Independent check of a generated amalgamation against buildsrc.

    A section is faithful when its text, after removing only the generated prototype block,
    equals the buildsrc .ino exactly.  Also checks every buildsrc .ino appears exactly once and the
    preamble is the template's."""
    src_dir = Path(src_dir) if src_dir else SRC
    template_preamble, _ = _template_parts()
    marks = list(SECTION.finditer(cpp))
    names = [m["name"] for m in marks]
    expected = sorted(p.name for p in src_dir.glob("*.ino"))
    mismatched, prototype_pairs = [], 0
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(cpp)
        body = cpp[m.end() + 1:end]
        if m["name"] == "Multiprotocol.ino":
            at, block = _prototype_block(body)
            prototype_pairs = (len(block) - 1) // 2
            lines = body.split("\n")
            body = "\n".join(lines[:at] + lines[at + len(block):])
        if body != (src_dir / m["name"]).read_text() + "\n":
            mismatched.append(m["name"])
    return {
        "faithful": not mismatched and sorted(names) == expected and len(set(names)) == len(names)
                    and cpp[:marks[0].start()] == template_preamble,
        "sections": len(names), "expected_sections": len(expected),
        "missing": sorted(set(expected) - set(names)), "duplicated": sorted({n for n in names if names.count(n) > 1}),
        "mismatched": mismatched, "prototype_pairs": prototype_pairs,
        "preamble_is_template": cpp[:marks[0].start()] == template_preamble,
    }


def amalgamate_legacy():
    """HISTORICAL recipe (images 7298e090, 0d42c629, 6673e126).  DEFECTIVE: splices only loop() and the
    SGF22 section, so every other buildsrc .ino change (notably Multi_Protos.ino) is NOT compiled.
    Kept only to reproduce those historical images; never use for a new image."""
    old = (BASE / "stock-id-template.cpp").read_text()
    main = (SRC / "Multiprotocol.ino").read_text()
    sgf = (SRC / "SGF22_nrf24l01.ino").read_text()
    start = old.index("\nvoid loop()\n{") + 1
    end = old.index("\nvoid End_Bind()\n{", start) + 1
    old = old[:start] + "#ifdef P51_DIAG_USB\nvoid p51_service();\n#endif\n" + main[main.index("void loop()"):main.index("void End_Bind()") ] + old[end:]
    prefix = '#line 1 "C:\\\\Users\\\\yofac\\\\Downloads\\\\RC-Development\\\\RC-Protocol-Lab-codex-tx\\\\p51-v13\\\\buildsrc\\\\stock-id\\\\Multiprotocol\\\\'
    start = old.rindex(prefix + 'SGF22_nrf24l01.ino"')
    end = old.index(prefix + 'SPI.ino"', start)
    return old[:start] + sgf + "\n" + old[end:]


def main():
    if not BOARD.is_dir() or not GCC.is_dir():
        raise SystemExit("Missing pinned STM32F1 1.3.1 board package or xPack ARM GCC 8.3.1-1.4")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "sketch").mkdir(exist_ok=True)
    (OUT / "preproc").mkdir(exist_ok=True)
    for header in SRC.glob("*.h"):
        shutil.copy2(header, OUT / "sketch" / header.name)
    cpp = OUT / "amalgamated.cpp"
    cpp.write_text(amalgamate())
    common = ["-std=gnu++11", "-mcpu=cortex-m3", "-mthumb", "-DF_CPU=72000000L",
              "-DARDUINO=10819", "-DARDUINO_MULTI_STM32_WITH_BOOT=131",
              "-DARDUINO_ARCH_STM32F1", "-DBOARD_generic_stm32f103c",
              "-DVECT_TAB_ADDR=0x8002000", "-DMCU_STM32F103CB",
              "-DGENERIC_BOOTLOADER", "-DARDUINO_MULTI_DEBUG", "-DSERIAL_USB",
              "-D__STM32F1__", "-DERROR_LED_PORT=GPIOB", "-DERROR_LED_PIN=1"]
    includes = [SRC, BOARD / "cores/maple", BOARD / "variants/generic_stm32f103c",
                BOARD / "system/libmaple/include", BOARD / "system/libmaple",
                BOARD / "system/libmaple/stm32f1/include",
                BOARD / "system/libmaple/usb/stm32f1",
                BOARD / "system/libmaple/usb/usb_lib", BOARD / "libraries/SPI/src",
                BOARD / "libraries/EEPROM"]
    inc = [arg for path in includes for arg in ("-I", str(path))]
    gpp = GCC / "arm-none-eabi-g++.exe"
    run([gpp, "-E", *common, *inc, cpp, "-o", OUT / "preproc/ctags_target_for_gcc_minus_e.cpp"])
    run([gpp, "-c", "-g", "-Os", "-ffunction-sections", "-fdata-sections", "-nostdlib",
         "--param", "max-inline-insns-single=500", "-fno-rtti", "-fno-exceptions",
         *common, *inc, cpp, "-o", OUT / "sketch.o"])
    linker = BOARD / "variants/generic_stm32f103c/ld"
    objects = ["board.cpp.o", "boards.cpp.o", "boards_setup.cpp.o", "start.S.o",
               "start_c.c.o", "EEPROM.cpp.o", "flash_stm32.c.o", "SPI.cpp.o", "core.a"]
    run([gpp, "-Os", "-Wl,--gc-sections", "-Wl,--defsym,end=_end", "-mcpu=cortex-m3",
         "-L" + str(linker), "-T" + str(linker / "bootloader_20.ld"),
         "-Wl,-Map," + str(OUT / "firmware.map"), "-o", OUT / "firmware.elf", "-mthumb",
         "-Wl,--start-group", OUT / "sketch.o", *(BASE / name for name in objects),
         "-lm", "-lgcc", "-Wl,--end-group"])
    binary = OUT / "Multiprotocol.ino.bin"
    run([GCC / "arm-none-eabi-objcopy.exe", "-O", "binary", OUT / "firmware.elf", binary])
    run([BOARD / "tools/win/do_version.exe", OUT, "Multiprotocol.ino", SRC, "MULTI_STM32_WITH_BOOT=131"])
    data = binary.read_bytes()
    if len(data) > 120808 or data[-24:] != b"multi-x00001b81-01030477":
        raise SystemExit("Built image fails flash size or MULTI signature check")
    print(f"Built {binary}: {len(data)} bytes")


if __name__ == "__main__":
    main()
