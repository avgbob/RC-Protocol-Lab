#!/usr/bin/env python3
"""Instruction count per compiled p51_service() call (max over a command mix and reconnect/drain paths).
python3 adv_cost.py <c2.elf> <c3x.elf>"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from adv_emu import AdvFw, frame, install_primask_tracker
from unicorn import UC_HOOK_CODE
sys.path.insert(0, "/home/claude/src/lab/independent-verification/tools")
from iv_spec_model import cfg

def run(elf):
    f = install_primask_tracker(AdvFw(elf)); n = [0]
    f.u.hook_add(UC_HOOK_CODE, lambda *a: n.__setitem__(0, n[0] + 1))
    worst = {}
    def svc(tag, k=3):
        for _ in range(k):
            n[0] = 0; f.service(1); worst[tag] = max(worst.get(tag, 0), n[0])
            if f.restart_pending(): f.protocol_init()
    for i, b in enumerate(["HELLO", "CAPS", "VERBS", "STATUS", "ARM n 60 PMRF", "SET preset RX04", "VALIDATE",
                           f"APPLY {cfg(4)}", "STATUS", "PING", "STOP"], 1):
        f.send(frame(f"{i} {b}")); svc(b.split()[0])
        f.send(frame(f"{i} {b}")); svc(b.split()[0] + "_dup")
    f.send("Z" * 250); svc("overlong_64B_read", 5)
    f.send(frame("40 STATUS") * 6); f.line_state(False); svc("drain_no_host", 5)
    f.line_state(True); f.send(frame("41 STATUS") * 6); f.line_state(False); f.line_state(True); svc("stale_discard", 6)
    return worst

for e in sys.argv[1:]:
    w = run(e); print(e, "max", max(w.values()), sorted(w.items(), key=lambda x: -x[1])[:6])
