#!/usr/bin/env python3
"""
Real MultiProtocol full integration build benchmark across:
  Targets: STM32_4in1_AIR, STM32_5in1_AIR, T18_5in1_AIR, TLite_5in1_AIR, AVR_ATmega328P
  Telemetry: ON vs OFF
  Architectures: Arch A (V13 exact), Arch B (Shared Helpers), Arch C (Profile Engine)
Runs in disposable /tmp/mpm-real-builds; never modifies any repo or remote branch.
"""
import csv
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

FOLLOWUP_DIR = Path(__file__).resolve().parent.parent
BUILD_DIR = Path("/tmp/mpm-real-builds")
MPM_SRC_REPO = Path(os.environ.get("MPM_SRC_REPO", "../avgbob-mpm-ro"))
MPM_REF = "origin/test/f35-v13-integration-20261218"

ENV = os.environ.copy()
ENV["ARDUINO_DIRECTORIES_DATA"] = "/tmp/mpm-toolchain/data"
ENV["ARDUINO_DIRECTORIES_DOWNLOADS"] = "/tmp/mpm-toolchain/downloads"
ENV["ARDUINO_DIRECTORIES_USER"] = "/tmp/mpm-toolchain/user"
ENV["PATH"] = "/tmp/mpm-toolchain/bin:" + ENV.get("PATH", "")

TARGETS = [
    {
        "id": "STM32_4in1_AIR",
        "fqbn": "multi4in1:STM32F1:multistm32f103cb:debug_option=none",
        "opts": ["opt_add MULTI_AIR", "opt_disable ENABLE_PPM"],
    },
    {
        "id": "STM32_5in1_AIR",
        "fqbn": "multi4in1:STM32F1:multistm32f103cb:debug_option=none",
        "opts": ["opt_add MULTI_AIR", "opt_disable ENABLE_PPM", "opt_disable CFLIE_NRF24L01_INO", "opt_enable SX1276_INSTALLED"],
    },
    {
        "id": "T18_5in1_AIR",
        "fqbn": "multi4in1:STM32F1:multi5in1t18int",
        "opts": ["opt_add MULTI_AIR", "opt_disable ENABLE_PPM", "opt_disable INVERT_TELEMETRY"],
    },
    {
        "id": "TLite_5in1_AIR",
        "fqbn": "multi4in1:STM32F1:multistm32f103cb:debug_option=none",
        "opts": ["opt_add MULTI_AIR", "opt_disable ENABLE_PPM", "opt_disable INVERT_TELEMETRY", 'opt_enable "MULTI_5IN1_INTERNAL JP_TLite"'],
    },
    {
        "id": "AVR_ATmega328P",
        "fqbn": "multi4in1:avr:multiatmega328p:bootloader=none",
        "opts": ["opt_disable CHECK_FOR_BOOTLOADER", "opt_disable $ALL_PROTOCOLS", "opt_enable SGF22_NRF24L01_INO"],
    },
]

def setup_repo():
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(f"git -C '{MPM_SRC_REPO}' archive '{MPM_REF}' | tar -x -C '{BUILD_DIR}'", shell=True)
    shutil.copy2(BUILD_DIR / "Multiprotocol/SGF22_nrf24l01.ino", BUILD_DIR / "SGF22_archA.ino.bak")
    shutil.copy2(BUILD_DIR / "Multiprotocol/_Config.h", BUILD_DIR / "_Config.h.bak")

def parse_build_output(text):
    flash = flash_max = ram = ram_max = None
    overflow_bytes = 0
    m_f = re.search(r"Sketch uses (\d+) bytes \(\d+%\) of program storage space\. Maximum is (\d+) bytes", text)
    if m_f:
        flash, flash_max = int(m_f.group(1)), int(m_f.group(2))
    m_r = re.search(r"Global variables use (\d+) bytes .*? Maximum is (\d+) bytes", text)
    if m_r:
        ram, ram_max = int(m_r.group(1)), int(m_r.group(2))
    m_ov = re.search(r"overflowed by (\d+) bytes", text)
    if m_ov:
        overflow_bytes = int(m_ov.group(1))
    return flash, flash_max, ram, ram_max, overflow_bytes

def sgf22_elf_bytes(elf_path, is_avr):
    if not elf_path.exists():
        return None
    nm = "/tmp/mpm-toolchain/data/packages/arduino/tools/avr-gcc/7.3.0-atmel3.6.1-arduino7/bin/avr-nm" if is_avr else \
         "/tmp/mpm-toolchain/data/packages/multi4in1/tools/xpack-arm-none-eabi-gcc/8.3.1-1.4/bin/arm-none-eabi-nm"
    out = subprocess.check_output([nm, "--print-size", "--size-sort", "-C", str(elf_path)], text=True)
    tot = 0
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) >= 4:
            sym = parts[3]
            if any(k in sym for k in ["SGF22_", "F35_", "sgf22_", "eng_", "C_BIND_ADDR", "C_HOP_TBL", "C_MOD4_ORD", "SGF22_PROFILES"]):
                tot += int(parts[1], 16)
    return tot

def run_one(target, telem_on, arch_name, ino_src):
    shutil.copy2(BUILD_DIR / "_Config.h.bak", BUILD_DIR / "Multiprotocol/_Config.h")
    shutil.copy2(ino_src, BUILD_DIR / "Multiprotocol/SGF22_nrf24l01.ino")
    out_dir = BUILD_DIR / "out_cur"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir()

    cfg_cmds = ["chmod +x ./buildroot/bin/*", "export PATH=$PWD/buildroot/bin:$PATH", "source ./buildroot/bin/buildFunctions", "getAllProtocols"] + target["opts"]
    if not telem_on:
        cfg_cmds.append("opt_disable SGF22_HUB_TELEMETRY")
    cfg_script = "\n".join(cfg_cmds)
    subprocess.check_call(["bash", "-c", cfg_script], cwd=BUILD_DIR, env=ENV)

    cache_dir = BUILD_DIR / ("cache_" + target["id"])
    cache_dir.mkdir(exist_ok=True)
    cmd = ["arduino-cli", "compile", "--fqbn", target["fqbn"], "--build-path", str(out_dir), "--build-cache-path", str(cache_dir), "Multiprotocol"]
    p = subprocess.run(cmd, cwd=BUILD_DIR, env=ENV, capture_output=True, text=True)
    combined = p.stdout + "\n" + p.stderr
    flash, flash_max, ram, ram_max, ov = parse_build_output(combined)
    is_avr = ":avr:" in target["fqbn"]
    elf = out_dir / "Multiprotocol.ino.elf"
    sgf22_sz = sgf22_elf_bytes(elf, is_avr) if p.returncode == 0 else None

    # If flash overflowed on linker, estimate total flash = flash_max + overflow_bytes if known (STM32F103CB = 122880 B)
    status = "PASS" if p.returncode == 0 else ("OVERFLOW" if ov > 0 else "FAIL")
    if status == "FAIL":
        print("  [FAIL STDERR]:", combined[-600:], flush=True)
    return {
        "target": target["id"],
        "fqbn": target["fqbn"],
        "telemetry": "ON" if telem_on else "OFF",
        "arch": arch_name,
        "status": status,
        "flash_bytes": flash,
        "flash_max_bytes": flash_max,
        "overflow_bytes": ov,
        "ram_bytes": ram,
        "ram_max_bytes": ram_max,
        "sgf22_elf_symbol_bytes": sgf22_sz,
    }

def main():
    setup_repo()
    archs = [
        ("ArchA_V13", BUILD_DIR / "SGF22_archA.ino.bak"),
        ("ArchB_SharedHelpers", FOLLOWUP_DIR / "build_results/SGF22_archB.ino"),
        ("ArchC_ProfileEngine", FOLLOWUP_DIR / "build_results/SGF22_archC.ino"),
    ]
    rows = []
    for t in TARGETS:
        for telem_on in [True, False]:
            base_flash = None
            base_ov = None
            for aname, isrc in archs:
                r = run_one(t, telem_on, aname, isrc)
                if aname == "ArchA_V13":
                    base_flash = r["flash_bytes"]
                    base_ov = r["overflow_bytes"]
                if r["flash_bytes"] is not None and base_flash is not None:
                    r["delta_flash_vs_archA"] = r["flash_bytes"] - base_flash
                elif r["overflow_bytes"] > 0 and base_ov is not None and base_ov > 0:
                    r["delta_flash_vs_archA"] = r["overflow_bytes"] - base_ov
                else:
                    r["delta_flash_vs_archA"] = None
                rows.append(r)
                print(f"{r['target']:15s} telem={r['telemetry']:3s} {r['arch']:19s} -> {r['status']:8s} flash={str(r['flash_bytes']):>7s}/{str(r['flash_max_bytes']):>7s} ov={r['overflow_bytes']:4d} dA={str(r['delta_flash_vs_archA']):>5s} ram={str(r['ram_bytes']):>5s} sgf22_sym={str(r['sgf22_elf_symbol_bytes']):>5s}", flush=True)

    json_out = FOLLOWUP_DIR / "data/real_mpm_build_results.json"
    json_out.write_text(json.dumps(rows, indent=2) + "\n")

    csv_out = FOLLOWUP_DIR / "TARGET_ARCHITECTURE_SIZE_COMPARISON.csv"
    fieldnames = [
        "target", "fqbn", "telemetry", "arch", "status",
        "flash_bytes", "flash_max_bytes", "overflow_bytes", "delta_flash_vs_archA",
        "ram_bytes", "ram_max_bytes", "sgf22_elf_symbol_bytes"
    ]
    with csv_out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    print(f"\nWrote {json_out} and {csv_out}")

if __name__ == "__main__":
    main()
