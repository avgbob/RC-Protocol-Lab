#!/usr/bin/env python3
"""USBCTL2 vs c3x on the compiled images: flash, RAM, stack depth, masked-interrupt window, service time (emulated).
    python3 takeover/verification/measure_c3x_cost.py --c2 <elf> --c3x <elf> --tc <toolchain bin> [--json out]"""
import argparse, json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_dtr_race import Mod, lines_of  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_SP  # noqa: E402


def sizes(tc, elf):
    out = subprocess.run([f"{tc}/arm-none-eabi-size", "-A", elf], capture_output=True, text=True).stdout
    d = {l.split()[0]: int(l.split()[1]) for l in out.splitlines() if l.startswith(".")}
    return {"flash": d[".text"] + d.get(".data", 0) + d.get(".init_array", 0), "ram": d.get(".data", 0) + d[".bss"]}


def run(elf, nm, lines):
    m = Mod(elf, nm); m.send("1 HELLO"); m.raw = True
    low = {"sp": 0x20004FF0}
    def hook(uc, a, s, _): low["sp"] = min(low["sp"], uc.reg_read(UC_ARM_REG_SP))
    h = m.e.u.hook_add(UC_HOOK_CODE, hook)
    idle = max(m.e.call("p51_service()") for _ in range(5))
    m.e.rx += lines_of(lines); worst = 0
    for _ in range(6):
        m.t += 1; m.e.set_ms(m.t); worst = max(worst, m.e.call("p51_service()")); m.e.out.clear()
    m.e.u.hook_del(h)
    return {"idle_instr": idle, "worst_call_instr": worst, "stack_bytes": 0x20004FF0 - low["sp"]}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--c2", required=True); ap.add_argument("--c3x", required=True)
    ap.add_argument("--tc", required=True); ap.add_argument("--json"); a = ap.parse_args()
    nm = f"{a.tc}/arm-none-eabi-nm"; r = {}
    for name, elf in (("c2", a.c2), ("c3x", a.c3x)):
        r[name] = sizes(a.tc, elf)
        r[name].update({f"status_{k}": v for k, v in run(elf, nm, ["2 STATUS"]).items()})
        r[name].update({f"burst_{k}": v for k, v in run(elf, nm, ["2 PING", "3 CAPS", "4 VERBS", "5 STATUS"]).items()})
    r["delta"] = {k: r["c3x"][k] - r["c2"][k] for k in r["c2"]}
    print(json.dumps(r, indent=1))
    if a.json: Path(a.json).write_text(json.dumps(r, indent=1) + "\n")


if __name__ == "__main__":
    main()
