#!/usr/bin/env python3
"""Milestone E resource measurement: flash/RAM from the ELF sections; measured stack depth and instructions per call
(main-loop service call and protocol callback) on the compiled images, c4 r3 vs e2, over the same scenarios.

Stack depth is the deepest SP reached below the call's entry SP (0x20004FF0) by any instruction of the call, injected
interrupts included. It is a measurement over the exercised paths, not a static worst-case bound.
    python3 measure_resources.py [--json out.json]"""
import argparse, json, os, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / "backend")); sys.path.insert(0, str(HERE.parents[1] / "takeover/verification"))
from unicorn.arm_const import UC_ARM_REG_SP   # noqa: E402
import candidates as C                       # noqa: E402
import test_milestone_e as T                 # noqa: E402  (stored ELFs, helpers)
from usbctl3_emu import Radio                # noqa: E402

ENTRY_SP = 0x20004FF0
GCC = Path(os.environ.get("GCC_BIN", "/home/claude/tc/xpack-arm-none-eabi-gcc-8.3.1-1.4/bin"))


class Probe:
    """Wraps a board: per call, the instruction count and the lowest SP."""
    def __init__(self, b):
        self.b = b; self.min_sp = ENTRY_SP; self.worst = {"loop": [0, 0], "callback": [0, 0]}
        from unicorn import UC_HOOK_CODE
        b.u.hook_add(UC_HOOK_CODE, lambda uc, a, s, ud: self._sp(uc))
        orig_call = b.call
        def call(name, *args):
            self.min_sp = ENTRY_SP
            n = orig_call(name, *args)
            kind = "callback" if "callback" in name else "loop"
            w = self.worst[kind]; w[0] = max(w[0], n); w[1] = max(w[1], ENTRY_SP - self.min_sp)
            return n
        b.call = call

    def _sp(self, uc):
        sp = uc.reg_read(UC_ARM_REG_SP)
        if sp < self.min_sp: self.min_sp = sp


def scenario(elf, candidate_path):
    r, b = T.mk(elf, rx=0, ack_after=3); p = Probe(b); c = T.Ctl(r)
    c.arm(lease=120); c("CAPS"); c("STATUS")
    if candidate_path:
        c("CFG")
        for x in (T.cand("3A7C91", a1=20, grid=True), T.cand("FF0001", hops=[5, 77, 40, 12], crc="00", a0="AA")):
            c.candidate(x); T.rf(b, 30); c("CFG")
        c.candidate(C.reference_candidate(6), bind_s=10, passes=1); r.pass_(); T.rf(b, 140)
        c("SET id 12345G"); c("VALIDATE")
    else:
        for n in (1, 6):
            c.preset(n); T.rf(b, 30)
    c("STOP", passes=4); T.rf(b, 30)
    r.radio("model", bind=True); r.pass_(); T.rf(b, 140)
    return p.worst


def sections(elf):
    out = subprocess.run([str(GCC / "arm-none-eabi-size"), "-A", elf], capture_output=True, text=True, check=True).stdout
    s = {l.split()[0]: int(l.split()[1]) for l in out.splitlines() if l.startswith(".")}
    nm = subprocess.run([str(GCC / "arm-none-eabi-nm"), "-S", "-C", elf], capture_output=True, text=True, check=True).stdout
    state = next(int(l.split()[1], 16) for l in nm.splitlines() if l.endswith(" p51ctl::S"))
    return {"flash_text_rodata_data": s[".text"] + s[".rodata"] + s[".data"], "ram_data_bss": s[".data"] + s[".bss"],
            "control_state_bytes": state}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--json"); a = ap.parse_args()
    bins = {"c4r3": T.IMG / "ctl-on-c4r3/P51_R2_USBCTL3_C4R3_CANDIDATE_HW_UNVALIDATED_AETR.bin",
            "e2": T.IMG / "development/e2/P51_R2_E2_DEVELOPMENT_HW_UNVALIDATED_AETR.bin"}
    res = {}
    for name, elf, cand_path in (("c4r3", T.C4, False), ("e2", T.E1, True)):
        w = scenario(elf, cand_path)
        res[name] = {"image_bytes": bins[name].stat().st_size, **sections(elf),
                     "max_instr_loop_call": w["loop"][0], "max_stack_loop_call": w["loop"][1],
                     "max_instr_callback": w["callback"][0], "max_stack_callback": w["callback"][1]}
    res["delta"] = {k: res["e2"][k] - res["c4r3"][k] for k in res["e2"]}
    res["flash_limit"] = 120808; res["e2_headroom"] = 120808 - res["e2"]["image_bytes"]
    print(json.dumps(res, indent=1))
    if a.json: Path(a.json).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
