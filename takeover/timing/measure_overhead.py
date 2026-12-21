#!/usr/bin/env python3
"""Instruction-count overhead of the timing probes, reference vs instrumented, on the compiled ELFs (emulated).

Same inputs to both images. Idle service calls are taken between reports (no report record due), so the difference
is the probes alone. Report service calls carry the five extra TI_ records (one per call, phases 4..8), which are
extra USB lines, not probe overhead, and are reported separately. CPI 1..2 bounds at 72 MHz give microseconds.
    python3 takeover/timing/measure_overhead.py --dir <build out> --nm <nm> --json out.json"""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ti_emulated import TiEmu, USART2_SR  # noqa: E402


def measure(elf, nm):
    e = TiEmu(elf, nm)
    e.w8("option", 0); e.w8("RX_num", 0); e.w8("protocol_flags", 0x80); e.w8("protocol", 97); e.w8("sub_protocol", 5)
    e.w32(USART2_SR, 0); e.timer(10000, 13000)
    ms = 2000
    for _ in range(60):
        ms += 50; e.set_ms(ms); e.service()
    idle = []
    for _ in range(10):                         # 10 calls 1 ms apart: no report due, no records queued
        ms += 1; e.set_ms(ms); idle.append(e.service())
    cb = [e.call("p51_note_callback(unsigned short)", 0) for _ in range(5)]
    isr = [e.call("__irq_usart2") for _ in range(5)]
    return {"idle_service": idle, "note_callback": cb, "usart2_isr_no_byte": isr}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--nm", required=True)
    ap.add_argument("--json"); a = ap.parse_args()
    out = {}
    for ref, ti in (("r2", "r2-ti"), ("tfix", "tfix-ti"), ("ctl-on", "ctl-ti"), ("ctl3x", "ctl3x-ti")):
        m0, m1 = measure(f"{a.dir}/{ref}/firmware.elf", a.nm), measure(f"{a.dir}/{ti}/firmware.elf", a.nm)
        row = {}
        for k in m0:
            d = max(m1[k]) - max(m0[k])
            row[k] = {"ref_instr": max(m0[k]), "ti_instr": max(m1[k]), "added_instr": d,
                      "added_us_cpi1": round(d / 72, 2), "added_us_cpi2": round(2 * d / 72, 2)}
        out[ti] = row
        print(ti, {k: (v["ref_instr"], v["ti_instr"], v["added_instr"]) for k, v in row.items()})
    if a.json: Path(a.json).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
