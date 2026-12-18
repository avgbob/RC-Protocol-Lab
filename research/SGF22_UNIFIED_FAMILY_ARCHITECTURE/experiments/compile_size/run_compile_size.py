#!/usr/bin/env python3
"""
Isolated compile-size benchmark for SGF22-family architectures A, B, and C.
Compiles standalone research-only C translation units (never modifying MPM source)
and verifies functional byte-equivalence across all 6 subprotocols.
"""
import json
import re
import subprocess
from pathlib import Path

EXP_DIR = Path(__file__).resolve().parent
DATA_OUT = EXP_DIR.parents[1] / "data" / "compile_size_results.json"

def run(cmd):
    p = subprocess.run(cmd, cwd=EXP_DIR, capture_output=True, text=True, check=True)
    return p.stdout.strip()

def parse_size(obj_path):
    out = run(["size", "-A", str(obj_path)])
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
        "text_bytes": text,
        "rodata_bytes": rodata,
        "data_bytes": data,
        "bss_bytes": bss,
        "rom_total_bytes": text + rodata + data,
        "ram_static_bytes": data + bss,
    }

def main():
    gcc_ver = run(["gcc", "--version"]).splitlines()[0]
    arch_target = run(["gcc", "-dumpmachine"])
    results = {"compiler": gcc_ver, "target_isa": arch_target, "builds": {}}

    for opt in ["-Os", "-O2"]:
        build = {}
        for name in ["arch_a_existing", "arch_b_shared_helpers", "arch_c_profile_engine"]:
            obj = EXP_DIR / f"{name}{opt.replace('-', '_')}.o"
            run(["gcc", opt, "-std=c11", "-Wall", "-Wextra",
                 "-fno-asynchronous-unwind-tables", "-fno-unwind-tables",
                 "-ffunction-sections", "-fdata-sections",
                 "-c", f"{name}.c", "-o", str(obj)])
            build[name] = parse_size(obj)
            obj.unlink()
        base_rom = build["arch_a_existing"]["rom_total_bytes"]
        for k, v in build.items():
            v["delta_rom_vs_arch_a_bytes"] = v["rom_total_bytes"] - base_rom
            v["delta_rom_vs_arch_a_pct"] = round(100.0 * (v["rom_total_bytes"] - base_rom) / base_rom, 2)
        results["builds"][opt] = build

    # Link and run functional equivalence test
    bin_path = EXP_DIR / "test_equivalence_bin"
    run(["gcc", "-Os", "-std=c11", "-Wall", "-Wextra",
         "arch_a_existing.c", "arch_b_shared_helpers.c", "arch_c_profile_engine.c",
         "test_equivalence.c", "-o", str(bin_path)])
    eq_out = run([str(bin_path)])
    bin_path.unlink()
    results["equivalence_test"] = eq_out

    DATA_OUT.write_text(json.dumps(results, indent=2) + "\n")
    print(f"Wrote {DATA_OUT}")
    print(f"Compiler: {gcc_ver} ({arch_target})")
    print(eq_out)
    for opt, b in results["builds"].items():
        print(f"\n[{opt}]")
        for k, v in b.items():
            print(f"  {k:24s}: text={v['text_bytes']:4d} rodata={v['rodata_bytes']:3d} data={v['data_bytes']:2d} bss={v['bss_bytes']:2d} | ROM={v['rom_total_bytes']:4d} ({v['delta_rom_vs_arch_a_bytes']:+d} B, {v['delta_rom_vs_arch_a_pct']:+.1f}%) | RAM={v['ram_static_bytes']:2d}")

if __name__ == "__main__":
    main()
