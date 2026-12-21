#!/usr/bin/env python3
"""Emulated check of the instrumented timing builds (R2-TI, TFIX1-TI, USBCTL2-TI) on their COMPILED ELFs.

The real Thumb code runs in Unicorn (hopdiag-usb-audit/tools/emu_service.Emu). DWT CYCCNT is modelled as
"instructions executed since start + injected offset" (CPI 1). Real cycle counts differ (flash wait states,
pipeline refills); this test checks the probes are wired, the arithmetic and the window/report logic, NOT timing.
Each check is run against the instrumented ELF and the uninstrumented reference (which must emit no TI_ record).

    python3 takeover/timing/test_ti_emulated.py --dir <build_variants out dir> --nm <arm-none-eabi-nm> [--json out]
"""
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hopdiag-usb-audit/tools"))
import emu_service as es  # noqa: E402
from unicorn import UC_HOOK_MEM_READ  # noqa: E402

CYCCNT, TIM2_CNT, TIM2_CCR1, USART2_SR = 0xE0001004, 0x40000024, 0x40000034, 0x40004400
LONG_GAP = 72000 * 30


class TiEmu(es.Emu):
    def __init__(self, elf, nm):
        super().__init__(elf, nm)
        self.total, self.cyc_offset = 0, 0
        self.inject_isr = 0                     # cycles of a simulated nested ISR, applied once at the next micros()
        self.micros = self.sym.get("micros()")
        self.u.hook_add(UC_HOOK_MEM_READ, self._mem, begin=CYCCNT, end=CYCCNT + 3)

    def _code(self, uc, addr, size, _):
        self.total += 1
        if self.inject_isr and addr == self.micros:
            # an interrupt of N cycles inside the service call: the clock advances N and the USART2 ISR total
            # (p51ti.isr_run, offset 8: bool on, uint32 probe_cyc, uint32 isr_run) grows by the same N
            n, self.inject_isr = self.inject_isr, 0
            self.cyc_offset += n
            a = self.sym["p51ti"] + 8
            v = int.from_bytes(uc.mem_read(a, 4), "little")
            uc.mem_write(a, ((v + n) & 0xFFFFFFFF).to_bytes(4, "little"))
        super()._code(uc, addr, size, _)

    def _mem(self, uc, access, addr, size, value, _):
        uc.mem_write(CYCCNT, ((self.total + self.cyc_offset) & 0xFFFFFFFF).to_bytes(4, "little"))

    def w32(self, addr, v): self.u.mem_write(addr, (v & 0xFFFFFFFF).to_bytes(4, "little"))

    def timer(self, cnt, ccr1):
        self.w32(TIM2_CNT, cnt); self.w32(TIM2_CCR1, ccr1)

    def ti(self):
        out = {}
        for l in es.lines(self.out):
            f = l.split("*")[0].split(",")
            for i, x in enumerate(f):
                if x.startswith("TI_"):
                    out.setdefault(x, []).append(f[i + 1:])
        return out


def scenario_ref(elf, nm):
    e = TiEmu(elf, nm)
    e.w8("option", 0); e.w8("RX_num", 0); e.w8("protocol_flags", 0x80); e.w8("protocol", 97); e.w8("sub_protocol", 5)
    ms = 2000
    for _ in range(100):
        ms += 50; e.set_ms(ms); e.service()
    return {"ti": e.ti(), "svc_instr": [], "integrity": es.check_integrity(e.out)}


def scenario(elf, nm):
    e = TiEmu(elf, nm)
    e.w8("option", 0); e.w8("RX_num", 0); e.w8("protocol_flags", 0x80)
    e.w8("protocol", 97); e.w8("sub_protocol", 5)
    e.w32(USART2_SR, 0)                         # no RXNE: the ISR body takes its "no byte" path
    res = {"svc_instr": [], "margin_ticks": []}
    # margins (ticks, int16 of CCR1-CNT) presented at service exit; the minimum must be reported
    margins = [3000, 1200, 150, 2500, -40, 900]
    ms = 2000
    e.set_ms(ms); e.timer(10000, 13000)
    for _ in range(60):                         # warm-up: DWT enabled, at least one full report emitted
        ms += 50; e.set_ms(ms); e.service()
    base_n = len(e.ti().get("TI_INFO", []))
    # inject right after a report has been emitted, so everything below falls into one window
    while len(e.ti().get("TI_INFO", [])) == base_n:
        ms += 50; e.set_ms(ms); e.service()
    k = len(e.ti()["TI_INFO"])
    # callbacks: 4 normal 15.9 ms gaps, then one lost-compare gap (+32.768 ms)
    gaps = [72 * 15910] * 4 + [72 * (15910 + 32768)] + [72 * 15910]
    for g in gaps:
        e.cyc_offset += g
        e.call("p51_note_callback(unsigned short)", 0)
    # protocol re-init: the next callback is skipped (p51_skip_late), so its 60 ms gap is not a lost compare
    e.w8("p51_skip_late", 1); e.cyc_offset += 72 * 60000
    e.call("p51_note_callback(unsigned short)", 0)
    e.cyc_offset += 72 * 15910
    e.call("p51_note_callback(unsigned short)", 0)
    isr_n = 7
    for _ in range(isr_n):
        e.call("__irq_usart2")
    for m in margins:
        e.timer(10000, (10000 + m) & 0xFFFF)
        ms += 10; e.set_ms(ms)
        res["svc_instr"].append(e.service()); res["margin_ticks"].append(m)
    e.inject_isr = res["nested_isr"] = 50000    # one service call interrupted by a 50,000-cycle ISR
    ms += 10; e.set_ms(ms); e.service()
    e.timer(10000, 13000)
    while len(e.ti().get("TI_INFO", [])) < k + 2:   # the window holding the injections, then one empty window
        ms += 50; e.set_ms(ms); e.service()
    ti = e.ti()
    res["ti"] = {key: v[k] for key, v in ti.items()} if ti else {}
    res["ti2"] = {key: v[k + 1] for key, v in ti.items()} if ti else {}
    res["isr_n"] = isr_n; res["integrity"] = es.check_integrity(e.out)
    # the validation tool's analyser on the firmware's own output lines
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hopdiag-usb-audit/host"))
    import p51_validation as V
    res["stage_analyser"] = V.ti_analyse([l.split("*")[0] for l in es.lines(e.out) if l.startswith("P,")])
    return res


def checks(r, instrumented):
    c = {}
    if not instrumented:
        c["reference emits no TI_ record"] = not r["ti"]
        return c
    ti = r["ti"]
    c["all five TI_ records emitted"] = all(k in ti for k in ("TI_SVC", "TI_MARGIN", "TI_ISR", "TI_CB", "TI_INFO"))
    if not c["all five TI_ records emitted"]:
        return c
    svc, mar, isr, cb, info = (ti[k] for k in ("TI_SVC", "TI_MARGIN", "TI_ISR", "TI_CB", "TI_INFO"))
    n = lambda s: int(s, 0) if not s.startswith("-") else int(s)
    c["TI_INFO clock 72 MHz, version 1"] = n(info[1]) == 72000000 and n(info[2]) == 1
    c["TI_INFO probe overhead small (<= 4 instr)"] = 0 < n(info[0]) <= 4
    c["TI_MARGIN min = injected min (-40 ticks)"] = (n(mar[0]) & 0xFFFFFFFF) == (-40 & 0xFFFFFFFF)
    c["TI_MARGIN <100us count (2: 150, -40)"] = n(mar[1]) == 2
    c["TI_MARGIN <0 count (1)"] = n(mar[2]) == 1
    c["TI_CB one long gap"] = n(cb[0]) == 1
    c["TI_CB first long gap ~ +32.768 ms"] = abs(n(cb[2]) - 72 * (15910 + 32768)) < 2000
    c["TI_CB max gap = long gap"] = n(cb[1]) == n(cb[2])
    c["TI_ISR count = calls"] = n(isr[2]) == r["isr_n"]
    c["TI_ISR total >= count x max>0"] = n(isr[1]) > 0 and n(isr[0]) >= n(isr[1])
    wall, excl = n(svc[0]), n(svc[1])
    c["TI_SVC wall max >= every injected service call (probe placement excludes <= 40 instr)"] = wall >= max(r["svc_instr"]) - 40
    c["TI_SVC wall max includes the nested ISR"] = wall >= r["nested_isr"]
    c["TI_SVC exclusive excludes the nested ISR"] = excl < r["nested_isr"] and excl >= max(r["svc_instr"]) - 40
    c["TI_SVC calls counted"] = n(svc[2]) >= len(r["svc_instr"])
    ti2 = r["ti2"]
    c["next window: no long gap"] = n(ti2["TI_CB"][0]) == 0
    c["next window: no USART2 ISR"] = n(ti2["TI_ISR"][2]) == 0
    c["next window: margin min back to idle value (3000)"] = n(ti2["TI_MARGIN"][0]) == 3000
    c["all lines checksum-valid"] = r["integrity"]["n_bad"] == 0
    sa = r["stage_analyser"]
    c["validation-tool analyser reads firmware TI_ windows"] = sa["windows"] >= 2 and sa["reporting_ok"]
    c["validation-tool analyser: margin min -20 us, 1 negative, 1 long gap"] = (sa["margin_min_us"] == -20 and
                                                                            sa["margin_neg"] == 1 and sa["long_gaps"] == 1)
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True); ap.add_argument("--nm", required=True); ap.add_argument("--json")
    a = ap.parse_args()
    pairs = [("r2", False), ("r2-ti", True), ("tfix", False), ("tfix-ti", True), ("ctl-on", False), ("ctl-ti", True), ("ctl3x", False), ("ctl3x-ti", True)]
    report, ok = {}, True
    for v, inst in pairs:
        r = (scenario if inst else scenario_ref)(str(Path(a.dir) / v / "firmware.elf"), a.nm)
        c = checks(r, inst)
        report[v] = {"checks": c, "ti": r["ti"], "svc_instr": r["svc_instr"]}
        for k, p in c.items():
            print(f"{'PASS' if p else 'FAIL'}  {v:8} {k}")
            ok &= bool(p)
    if a.json:
        Path(a.json).write_text(json.dumps(report, indent=1))
    print("ALL PASS" if ok else "FAILURES")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
