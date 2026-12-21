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


def amalgamate():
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
