#!/usr/bin/env python3
"""
Compile-size and instruction-count comparison of 8 complete 20-channel SGF22
frequency-table generators on pinned MultiProtocol STM32 Cortex-M3 and AVR toolchains.
"""
import json
import re
import subprocess
import tempfile
from pathlib import Path

ARM_BIN = Path("/tmp/mpm-toolchain/data/packages/multi4in1/tools/xpack-arm-none-eabi-gcc/8.3.1-1.4/bin")
AVR_BIN = Path("/tmp/mpm-toolchain/data/packages/arduino/tools/avr-gcc/7.3.0-atmel3.6.1-arduino7/bin")

CANDIDATES = {
    "F0_rom_lut_20b": r"""
#include <stdint.h>
#include <string.h>
void set_hops(uint8_t r, uint8_t out[4]) {
    static const uint8_t hop[5][4] = {
        { 0x0C, 0x2A, 0x1B, 0x39 },
        { 0x0F, 0x2D, 0x1E, 0x3D },
        { 0x12, 0x31, 0x21, 0x41 },
        { 0x15, 0x34, 0x24, 0x44 },
        { 0x18, 0x37, 0x27, 0x47 }
    };
    memcpy(out, hop[r], 4);
}
""",
    "F1_pascal_piecewise": r"""
#include <stdint.h>
void set_hops(uint8_t r, uint8_t out[4]) {
    uint8_t h0 = (uint8_t)(12 + 3 * r);
    uint8_t h1 = (uint8_t)(h0 + 30 + (r > 1));
    out[0] = h0;
    out[1] = h1;
    out[2] = (uint8_t)(h0 + 15);
    out[3] = (uint8_t)(h1 + 15 + (r > 0));
}
""",
    "F2_shared_band_offsets": r"""
#include <stdint.h>
void set_hops(uint8_t r, uint8_t out[4]) {
    uint8_t b0 = (uint8_t)(12 + 3 * r);
    uint8_t c2 = (uint8_t)(r >= 2);
    out[0] = b0;
    out[2] = (uint8_t)(b0 + 15);
    out[1] = (uint8_t)(b0 + 30 + c2);
    out[3] = (uint8_t)(b0 + 45 + (r != 0) + c2);
}
""",
    "F3_increment_carry_loop": r"""
#include <stdint.h>
void set_hops(uint8_t r, uint8_t out[4]) {
    uint8_t v = (uint8_t)(12 + 3 * r);
    out[0] = v;
    v = (uint8_t)(v + 15); out[2] = v;
    v = (uint8_t)(v + 15 + (r >= 2)); out[1] = v;
    v = (uint8_t)(v + 15 + (r >= 1)); out[3] = v;
}
""",
    "F4_bitmask_correction": r"""
#include <stdint.h>
void set_hops(uint8_t r, uint8_t out[4]) {
    /* 2 bits per row for B2 (0,0,1,1,1 = 0x1C) and B3 (0,1,2,2,2 = 0x2A4) */
    uint8_t b0 = (uint8_t)(12 + 3 * r);
    uint8_t m2 = (uint8_t)((0x1Cu >> r) & 1u);
    uint8_t m3 = (uint8_t)((0x2A4u >> (2u * r)) & 3u);
    out[0] = b0;
    out[2] = (uint8_t)(b0 + 15);
    out[1] = (uint8_t)(b0 + 30 + m2);
    out[3] = (uint8_t)(b0 + 45 + m3);
}
""",
    "F5_bitwise_branchless": r"""
#include <stdint.h>
void set_hops(uint8_t r, uint8_t out[4]) {
    uint8_t b0 = (uint8_t)(12 + r + (r << 1));
    uint8_t ge2 = (uint8_t)((r >> 1) != 0);
    uint8_t ge1 = (uint8_t)(r != 0);
    out[0] = b0;
    out[2] = (uint8_t)(b0 + 15);
    out[1] = (uint8_t)(b0 + 30 + ge2);
    out[3] = (uint8_t)(b0 + 45 + ge1 + ge2);
}
""",
    "F6_rounding_mixed": r"""
#include <stdint.h>
void set_hops(uint8_t r, uint8_t out[4]) {
    out[0] = (uint8_t)(12 + 3 * r);
    out[2] = (uint8_t)(27 + 3 * r);
    out[1] = (uint8_t)(42 + (10 * r + 1) / 3);
    out[3] = (uint8_t)(57 + 3 * r + (r > 0) + (r > 1));
}
""",
    "F7_compact_row_delta_lut": r"""
#include <stdint.h>
void set_hops(uint8_t r, uint8_t out[4]) {
    static const uint8_t b0[5] = { 12, 15, 18, 21, 24 };
    static const uint8_t d1[5] = { 30, 30, 31, 31, 31 };
    static const uint8_t d3[5] = { 45, 46, 47, 47, 47 };
    uint8_t v = b0[r];
    out[0] = v;
    out[2] = (uint8_t)(v + 15);
    out[1] = (uint8_t)(v + d1[r]);
    out[3] = (uint8_t)(v + d3[r]);
}
""",
}

TEST_MAIN = r"""
#include <stdint.h>
#include <stdio.h>
void set_hops(uint8_t r, uint8_t out[4]);
int main(void) {
    const uint8_t exp[5][4] = {
        {12,42,27,57}, {15,45,30,61}, {18,49,33,65}, {21,52,36,68}, {24,55,39,71}
    };
    for (uint8_t r = 0; r < 5; r++) {
        uint8_t out[4] = {0};
        set_hops(r, out);
        for (int i = 0; i < 4; i++) {
            if (out[i] != exp[r][i]) {
                printf("MISMATCH r=%u i=%d got=%u exp=%u\n", r, i, out[i], exp[r][i]);
                return 1;
            }
        }
    }
    return 0;
}
"""

def parse_size(size_bin, obj):
    out = subprocess.check_output([str(size_bin), "-A", str(obj)], text=True)
    secs = {}
    for line in out.splitlines():
        m = re.match(r"^(\.\S+)\s+(\d+)\s+", line)
        if m:
            secs[m.group(1)] = int(m.group(2))
    text = sum(v for k, v in secs.items() if k.startswith(".text"))
    rodata = sum(v for k, v in secs.items() if k.startswith(".rodata"))
    data = sum(v for k, v in secs.items() if k.startswith(".data"))
    return text, rodata, data, text + rodata + data

def count_insns(objdump_bin, obj):
    out = subprocess.check_output([str(objdump_bin), "-d", str(obj)], text=True)
    # Count disassembled instruction lines inside set_hops
    in_fn = False
    cnt = 0
    for line in out.splitlines():
        if "<set_hops>:" in line:
            in_fn = True
            continue
        if in_fn:
            if re.match(r"^[0-9a-f]+ <", line):
                break
            if re.match(r"^\s+[0-9a-f]+:\s+[0-9a-f ]+\t[a-z]", line):
                cnt += 1
    return cnt

def main():
    results = {"stm32_cortex_m3_os": {}, "avr_atmega328p_os": {}}
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "main.c").write_text(TEST_MAIN)
        for name, code in CANDIDATES.items():
            src = td / f"{name}.c"
            src.write_text(code)
            # 1. Host exactness check
            exe = td / f"{name}_host"
            subprocess.check_call(["gcc", "-Os", "-std=c11", str(src), str(td / "main.c"), "-o", str(exe)])
            subprocess.check_call([str(exe)])

            # 2. STM32 Cortex-M3 (-mcpu=cortex-m3 -mthumb -Os)
            arm_obj = td / f"{name}_arm.o"
            subprocess.check_call([
                str(ARM_BIN / "arm-none-eabi-gcc"),
                "-mcpu=cortex-m3", "-mthumb", "-Os", "-std=c11",
                "-ffunction-sections", "-fdata-sections",
                "-c", str(src), "-o", str(arm_obj)
            ])
            t, ro, d, tot = parse_size(ARM_BIN / "arm-none-eabi-size", arm_obj)
            insns = count_insns(ARM_BIN / "arm-none-eabi-objdump", arm_obj)
            results["stm32_cortex_m3_os"][name] = {
                "text": t, "rodata": ro, "data": d, "rom_total": tot, "insns": insns
            }

            # 3. AVR ATmega328P (-mmcu=atmega328p -Os)
            avr_obj = td / f"{name}_avr.o"
            subprocess.check_call([
                str(AVR_BIN / "avr-gcc"),
                "-mmcu=atmega328p", "-Os", "-std=c11",
                "-ffunction-sections", "-fdata-sections",
                "-c", str(src), "-o", str(avr_obj)
            ])
            t, ro, d, tot = parse_size(AVR_BIN / "avr-size", avr_obj)
            insns = count_insns(AVR_BIN / "avr-objdump", avr_obj)
            results["avr_atmega328p_os"][name] = {
                "text": t, "rodata": ro, "data": d, "rom_total": tot, "insns": insns
            }

    out_path = Path(__file__).resolve().parent.parent / "data" / "freq_formula_benchmark.json"
    out_path.write_text(json.dumps(results, indent=2) + "\n")
    print(f"Wrote {out_path}")
    print("\n=== STM32 Cortex-M3 (-Os, xpack-arm-none-eabi-gcc 8.3.1) ===")
    for k, v in results["stm32_cortex_m3_os"].items():
        print(f"  {k:26s}: text={v['text']:3d} rodata={v['rodata']:2d} | ROM={v['rom_total']:3d} B | insns={v['insns']:2d}")
    print("\n=== AVR ATmega328P (-Os, avr-gcc 7.3.0) ===")
    for k, v in results["avr_atmega328p_os"].items():
        print(f"  {k:26s}: text={v['text']:3d} rodata={v['rodata']:2d} data={v['data']:2d} | ROM={v['rom_total']:3d} B | insns={v['insns']:2d}")

if __name__ == "__main__":
    main()
