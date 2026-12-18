#!/usr/bin/env python3
"""
Isolated STM32 Cortex-M3 and AVR ATmega328P object-level audit of
Architectures A, B, and C using the pinned MultiProtocol compilers.
Measures .text, .rodata, .data, .bss, per-function stack usage (-fstack-usage),
callback/init instruction counts, and conditional branch counts.
"""
import json
import re
import subprocess
import tempfile
from pathlib import Path

ARM_BIN = Path("/tmp/mpm-toolchain/data/packages/multi4in1/tools/xpack-arm-none-eabi-gcc/8.3.1-1.4/bin")
AVR_BIN = Path("/tmp/mpm-toolchain/data/packages/arduino/tools/avr-gcc/7.3.0-atmel3.6.1-arduino7/bin")
EXP_DIR = Path(__file__).resolve().parents[2] / "experiments" / "compile_size"

ARCHS = [
    ("arch_a_existing", "archA_init", "archA_callback"),
    ("arch_b_shared_helpers", "archB_init", "archB_callback"),
    ("arch_c_profile_engine", "archC_init", "archC_callback"),
]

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
    bss = sum(v for k, v in secs.items() if k.startswith(".bss"))
    return {
        "text": text, "rodata": rodata, "data": data, "bss": bss,
        "rom_total": text + rodata + data, "ram_static": data + bss
    }

def parse_stack_usage(su_path):
    entries = {}
    if not su_path.exists():
        return entries
    for line in su_path.read_text().splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            fn = parts[0].split(":")[-1]
            entries[fn] = int(parts[1])
    return entries

def parse_objdump_stats(objdump_bin, obj, isa):
    out = subprocess.check_output([str(objdump_bin), "-d", str(obj)], text=True)
    fns = {}
    cur = None
    for line in out.splitlines():
        m_fn = re.match(r"^[0-9a-f]+\s+<([^>]+)>:", line)
        if m_fn:
            cur = m_fn.group(1)
            fns[cur] = {"insns": 0, "branches": 0}
            continue
        if cur is None:
            continue
        m_in = re.match(r"^\s+[0-9a-f]+:\s+[0-9a-f ]+\t([a-z][a-z0-9.]*)", line)
        if m_in:
            mn = m_in.group(1)
            fns[cur]["insns"] += 1
            if isa == "arm":
                if re.match(r"^(b(eq|ne|cs|hs|cc|lo|mi|pl|vs|vc|hi|ls|ge|lt|gt|le|)|cbz|cbnz|it|tbb|tbh)$", mn) or mn.startswith("b."):
                    fns[cur]["branches"] += 1
            else:
                if re.match(r"^(br[a-z]+|rjmp|ijmp|jmp|sbrc|sbrs|sbic|sbis|cpse)$", mn):
                    fns[cur]["branches"] += 1
    return fns

def main():
    results = {"stm32_cortex_m3_os": {}, "avr_atmega328p_os": {}}
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for name, init_fn, cb_fn in ARCHS:
            src = EXP_DIR / f"{name}.c"
            # STM32 Cortex-M3
            arm_obj = td / f"{name}_arm.o"
            arm_su = td / f"{name}_arm.su"
            subprocess.check_call([
                str(ARM_BIN / "arm-none-eabi-gcc"),
                "-mcpu=cortex-m3", "-mthumb", "-Os", "-std=c11",
                "-ffunction-sections", "-fdata-sections", "-fstack-usage",
                "-I", str(EXP_DIR), "-c", str(src), "-o", str(arm_obj)
            ])
            sz = parse_size(ARM_BIN / "arm-none-eabi-size", arm_obj)
            su = parse_stack_usage(arm_su)
            od = parse_objdump_stats(ARM_BIN / "arm-none-eabi-objdump", arm_obj, "arm")
            results["stm32_cortex_m3_os"][name] = {
                **sz,
                "max_fn_stack_bytes": max(su.values()) if su else 0,
                "stack_by_fn": su,
                "init_insns": od.get(init_fn, {}).get("insns", 0),
                "callback_insns": od.get(cb_fn, {}).get("insns", 0),
                "total_insns": sum(v["insns"] for v in od.values()),
                "total_branches": sum(v["branches"] for v in od.values()),
                "callback_branches": od.get(cb_fn, {}).get("branches", 0),
                "functions": od,
            }

            # AVR ATmega328P
            avr_obj = td / f"{name}_avr.o"
            avr_su = td / f"{name}_avr.su"
            subprocess.check_call([
                str(AVR_BIN / "avr-gcc"),
                "-mmcu=atmega328p", "-Os", "-std=c11",
                "-ffunction-sections", "-fdata-sections", "-fstack-usage",
                "-I", str(EXP_DIR), "-c", str(src), "-o", str(avr_obj)
            ])
            sz = parse_size(AVR_BIN / "avr-size", avr_obj)
            su = parse_stack_usage(avr_su)
            od = parse_objdump_stats(AVR_BIN / "avr-objdump", avr_obj, "avr")
            results["avr_atmega328p_os"][name] = {
                **sz,
                "max_fn_stack_bytes": max(su.values()) if su else 0,
                "stack_by_fn": su,
                "init_insns": od.get(init_fn, {}).get("insns", 0),
                "callback_insns": od.get(cb_fn, {}).get("insns", 0),
                "total_insns": sum(v["insns"] for v in od.values()),
                "total_branches": sum(v["branches"] for v in od.values()),
                "callback_branches": od.get(cb_fn, {}).get("branches", 0),
                "functions": od,
            }

    out_path = Path(__file__).resolve().parent.parent / "data" / "target_object_audit.json"
    out_path.write_text(json.dumps(results, indent=2) + "\n")
    print(f"Wrote {out_path}")
    for target in ["stm32_cortex_m3_os", "avr_atmega328p_os"]:
        print(f"\n=== {target} ===")
        base_rom = results[target]["arch_a_existing"]["rom_total"]
        for k, v in results[target].items():
            d = v["rom_total"] - base_rom
            print(f"  {k:24s}: text={v['text']:4d} ro={v['rodata']:3d} bss={v['bss']:2d} | ROM={v['rom_total']:4d} ({d:+4d} B) | maxStk={v['max_fn_stack_bytes']:2d} | totInsn={v['total_insns']:3d} cbInsn={v['callback_insns']:3d} cbBr={v['callback_branches']:2d}")

if __name__ == "__main__":
    main()
