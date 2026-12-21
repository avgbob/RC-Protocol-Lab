#!/usr/bin/env python3
"""Run the COMPILED firmware's p51_service() (ARM Thumb code from the linked ELF) in the Unicorn CPU emulator.

Offline instrument for Phase I cases B (R2), C (control compiled in, option != 2), D (enabled, idle) and
E (active). It executes the real machine code: logger, USB-control core, snprintf (newlib) and all inlined helpers.
Only these are replaced, at their entry addresses: usb_cdcacm_tx/rx/data_available, USBSerial::operator bool
(data_available models libmaple faithfully: the ring count, also while no host is attached).
Peripheral registers (TIMER2, SysTick) are plain memory. Results are instruction counts, not cycles: the cycle and
microsecond figures derived from them are ESTIMATES (Cortex-M3 at 72 MHz, CPI 1.0 to 2.0 for flash wait states and
pipeline refills), not hardware timing.

    python3 emu_service.py --elf <firmware.elf> --nm <arm-none-eabi-nm> [--scenario all] --out results.json
"""
import argparse, json, re, subprocess
from pathlib import Path
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3

STOP = 0x0807FF00
MHZ = 72


class Emu:
    def __init__(self, elf, nm):
        self.sym = {}
        for l in subprocess.run([nm, "-C", elf], capture_output=True, text=True).stdout.splitlines():
            m = re.match(r"([0-9a-f]{8}) (\w) (.*)$", l)
            if m: self.sym.setdefault(m.group(3), int(m.group(1), 16))
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size in ((0x08000000, 0x80000), (0x20000000, 0x10000), (0x40000000, 0x30000), (0xE0000000, 0x100000)):
            self.u.mem_map(base, size)
        with open(elf, "rb") as f:
            e = ELFFile(f)
            for s in e.iter_segments():
                if s["p_type"] == "PT_LOAD" and s["p_filesz"]:
                    self.u.mem_write(s["p_vaddr"], s.data())
        self.host, self.tx_accept, self.rx = True, 64, bytearray()
        self.out = bytearray(); self.tx_calls = 0; self.tx_partial = 0; self.count = 0
        stubs = {"usb_cdcacm_tx": self._tx, "usb_cdcacm_rx": self._rx, "usb_cdcacm_data_available": self._avail, "USBSerial::operator bool()": self._bool}
        self.stub = {self.sym[k]: f for k, f in stubs.items() if k in self.sym}
        self.u.hook_add(UC_HOOK_CODE, self._code)
        self.ms = 1000; self.set_ms(1000)

    def _code(self, uc, addr, size, _):
        self.count += 1
        f = self.stub.get(addr)
        if f:
            uc.reg_write(UC_ARM_REG_R0, f(uc) & 0xFFFFFFFF)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def _tx(self, uc):
        p, n = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)
        k = min(n, self.tx_accept); self.tx_calls += 1
        if k < n: self.tx_partial += 1
        self.out += uc.mem_read(p, k); return k

    def _rx(self, uc):
        p, n = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)
        k = min(n, len(self.rx)); uc.mem_write(p, bytes(self.rx[:k])); del self.rx[:k]; return k

    # libmaple: usb_cdcacm_data_available() is the RX ring count, with no host or DTR condition (usb_cdcacm.c:447,
    # board package 1.3.1); the ring is cleared only by a USB bus reset. Returning 0 without a host (as before
    # 2026-12-21) hid stale bytes from any drain (IV-F012). `host` is USBSerial::operator bool (connected, configured, DTR).
    def _avail(self, uc): return len(self.rx)
    def _bool(self, uc): return 1 if self.host else 0

    def w8(self, name, v): self.u.mem_write(self.sym[name], bytes([v & 0xFF]))
    def r8(self, name): return self.u.mem_read(self.sym[name], 1)[0]
    def set_ms(self, ms):
        self.ms = ms; self.u.mem_write(self.sym["systick_uptime_millis"], (ms & 0xFFFFFFFF).to_bytes(4, "little"))

    def call(self, name, *args):
        a = self.sym[name]
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args): self.u.reg_write(r, v)
        self.u.reg_write(UC_ARM_REG_SP, 0x20004FF0); self.u.reg_write(UC_ARM_REG_LR, STOP | 1)
        self.count = 0
        self.u.emu_start(a | 1, STOP, count=2_000_000)
        return self.count

    def service(self):
        return self.call("p51_service()")

    def record(self, ev=1, a=1, b=2, c=3):
        return self.call("p51_record(P51_Event, unsigned long, unsigned long, unsigned long, unsigned char const*, unsigned char)", ev, a, b, c)


def frame(body):
    x = 0
    for ch in body.encode(): x ^= ch
    return f"{body}*{x:02X}"


def est(n):
    return {"instructions": n, "est_us_cpi1": round(n / MHZ, 1), "est_us_cpi2": round(2 * n / MHZ, 1)}


def lines(buf):
    return [l for l in buf.decode("latin-1").split("\n") if l]


def check_integrity(buf):
    """Every emitted line is complete with a valid checksum; P-record sequence numbers never go backwards."""
    bad, last, pz = [], -1, {"P": 0, "Z": 0}
    for l in lines(buf):
        body, _, ck = l.rpartition("*")
        x = 0
        start = 0
        for ch in body.encode("latin-1")[start:]: x ^= ch
        if l[0] in "PZ": pz[l[0]] += 1
        if ck != f"{x:02X}": bad.append(l); continue
        if l.startswith("P,"):
            s = int(l.split(",")[1])
            if s < last and last - s < 30000: bad.append("seq back: " + l)
            last = max(last, s)
    return {"lines": pz, "bad": bad[:5], "n_bad": len(bad)}


def base(elf, nm, option, ctl):
    e = Emu(elf, nm)
    e.w8("option", option); e.w8("RX_num", 0); e.w8("protocol_flags", 0x80)   # bit 7 set: BIND_DONE
    e.w8("protocol", 97); e.w8("sub_protocol", 5)   # SGF22 / F35, as on the bench (c2 refuses control out of scope)
    e.service(); e.service()                                                   # first calls: SESSION line, init
    return e


def scenario_idle(elf, nm, option, ctl, n=200):
    e = base(elf, nm, option, ctl); counts = []
    for i in range(n):
        e.set_ms(2000 + i); counts.append(e.service())
    return e, counts


def run(elf, nm, ctl):
    res = {}
    # B/C/D: idle (no records, no input) for option 0 (C when compiled in), 1, 2 (D when compiled in)
    for opt in (0, 1, 2):
        e, c = scenario_idle(elf, nm, opt, ctl)
        res[f"idle_option{opt}"] = {"max": est(max(c)), "median_instr": sorted(c)[len(c) // 2], "usb_bytes": len(e.out)}
    # logging load: 63 queued records drained (the ring is 64 deep)
    e = base(elf, nm, 0, ctl); e.out.clear()
    fill = [e.record(ev=1, a=i, b=i * 7, c=i * 13) for i in range(63)]
    calls = []
    while True:
        k = e.service(); calls.append(k)
        if len(calls) > 2000 or (e.r8("p51_head") == e.r8("p51_tail") and len(calls) > 3 and e.out.endswith(b"\n") and k < 400): break
    integ = check_integrity(bytes(e.out))
    res["log_drain_63"] = {"record_call_max": est(max(fill)), "service_max": est(max(calls)), "service_calls": len(calls),
                           "usb_bytes": len(e.out), "integrity": integ}
    # partial writes / backpressure on the logger (USB accepts 7 bytes per call, then nothing for 50 calls)
    e = base(elf, nm, 0, ctl); e.out.clear()
    for i in range(20): e.record(a=i)
    e.tx_accept = 7
    for _ in range(100): e.service()
    e.tx_accept = 0
    for _ in range(50): e.service()
    e.tx_accept = 64
    for _ in range(400): e.service()
    res["partial_and_backpressure"] = {"tx_calls": e.tx_calls, "partial_tx": e.tx_partial, "integrity": check_integrity(bytes(e.out))}
    if not ctl:
        return res
    # E: commands, compiled code end to end
    e = base(elf, nm, 2, ctl); e.out.clear()
    script = ["1 HELLO", "2 CAPS", "3 ARM n1 60 PMRF", "4 SET preset RX04", "5 VALIDATE", None, "7 STATUS", "8 STOP", "9 STATUS"]
    per = []
    for i, b in enumerate(script):
        if b is None:
            h = re.search(r"PENDING_RX04_([0-9a-f]{8})", e.out.decode()).group(1); b = f"6 APPLY {h}"
        e.rx += (frame(b) + "\n").encode(); e.set_ms(3000 + i * 100)
        calls = [e.service() for _ in range(6)]
        per.append({"cmd": b.split()[1], "service_max": est(max(calls)), "flag_after": e.r8("protocol_flags") & 2})
    out = e.out.decode("latin-1")
    res["commands"] = {"per_command": per, "replies": [l for l in out.split("\n") if l.startswith("Z,")],
                       "integrity": check_integrity(bytes(e.out))}
    # worst-case intake: 64 junk bytes, then an over-long line
    e = base(elf, nm, 2, ctl); e.rx += b"X" * 200 + b"\n"
    c = [e.service() for _ in range(6)]
    res["intake_overlong"] = {"service_max": est(max(c)), "reply": [l for l in e.out.decode().split("\n") if l.startswith("Z,")]}
    # interleaving: replies while the logger has a backlog, USB accepting 5 bytes per call
    e = base(elf, nm, 2, ctl); e.out.clear()
    for i in range(30): e.record(a=i)
    e.tx_accept = 5
    for i in range(1, 6): e.rx += (frame(f"{i} PING") + "\n").encode()
    for _ in range(3000): e.service()
    integ = check_integrity(bytes(e.out))
    res["interleave_backlog"] = {"integrity": integ, "z_lines": integ["lines"]["Z"], "p_lines": integ["lines"]["P"]}
    # disconnect watchdog on compiled code
    e = base(elf, nm, 2, ctl)
    for i, b in enumerate(["1 HELLO", "2 ARM n1 60 PMRF"]):
        e.rx += (frame(b) + "\n").encode(); [e.service() for _ in range(4)]
    armed = e.u.mem_read(e.sym["p51ctl::S"], 1)[0]
    e.set_ms(e.ms + 2001); e.service()
    res["link_watchdog"] = {"armed_before": armed, "armed_after": e.u.mem_read(e.sym["p51ctl::S"], 1)[0]}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--elf", action="append", required=True, help="NAME=path, repeatable")
    ap.add_argument("--nm", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    allres = {}
    for spec in a.elf:
        name, path = spec.split("=", 1)
        syms = subprocess.run([a.nm, "-C", path], capture_output=True, text=True).stdout
        ctl = "p51ctl::S" in syms
        allres[name] = {"control_compiled_in": ctl, **run(path, a.nm, ctl)}
    allres["_note"] = "Unicorn execution of the compiled Thumb code. Instruction counts are exact for the emulated paths; microseconds are estimates (72 MHz, CPI 1-2), not hardware measurements."
    Path(a.out).write_text(json.dumps(allres, indent=1) + "\n")
    print(json.dumps(allres, indent=1)[:6000])


if __name__ == "__main__":
    main()
