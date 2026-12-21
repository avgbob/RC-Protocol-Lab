#!/usr/bin/env python3
"""Takeover's own reproduction of IV-F001..F003 (and the bind-state and reconnect cases) on a COMPILED USBCTL1 image.

Method, deliberately different from the independent session's iv_ctl_emu.py:
  * driver: the USB audit's emu_service.Emu (Unicorn, real Thumb code, USB stubs only);
  * the restart path is driven as compiled loop() does it: two p51_service() calls per idle pass, then
    Update_All's consumption (CHANGE_PROTOCOL_FLAG_off; protocol_init -> compiled SGF22_init());
  * the verdicts are written against CONTROL_PROTOCOL.md's own words, not against the IV spec model.

    python3 repro_usbctl1.py --elf <firmware.elf> --nm <arm-none-eabi-nm> [--json out.json]
Exit 0 always; the JSON says, per case, whether the image behaves as the contract requires."""
import argparse, json, sys
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(LAB / "hopdiag-usb-audit" / "tools"))
from emu_service import Emu, frame  # noqa: E402

PROTO_SGF22, SGF22_F35, PROTO_BAYANG = 97, 5, 14
CHANGE, BIND_DONE_BIT = 0x02, 0x80


class FaithfulEmu(Emu):
    """libmaple-faithful USB stub: usb_cdcacm_data_available() is the ring count, with NO host or DTR condition
    (cores/maple/libmaple/usb/stm32f1/usb_cdcacm.c:447, board package 1.3.1). emu_service.Emu and the independent
    session's iv_ctl_emu both return 0 while no host is attached, which hides stale bytes from any drain."""

    def _avail(self, uc): return len(self.rx)


class Module:
    def __init__(self, elf, nm, protocol=PROTO_SGF22, sub=SGF22_F35, option=2, rx=0, binding=False):
        self.e = FaithfulEmu(elf, nm); self.t = 1000
        for k, v in (("protocol", protocol), ("sub_protocol", sub), ("option", option), ("RX_num", rx)):
            self.e.w8(k, v)
        self.e.w8("protocol_flags", 0 if binding else BIND_DONE_BIT)
        self.restarts = 0; self.lines = []
        self.restart()                                     # a first protocol_init, as at power-up

    # --- environment
    def flag(self): return bool(self.e.r8("protocol_flags") & CHANGE)
    def set_binding(self, b):
        f = self.e.r8("protocol_flags"); self.e.w8("protocol_flags", (f & ~BIND_DONE_BIT) if b else (f | BIND_DONE_BIT))
    def epoch(self): return int.from_bytes(self.e.u.mem_read(self.e.sym["p51_epoch"], 2), "little")

    # --- what compiled loop() does
    def service_pass(self, ms=10):
        """One idle pass: two p51_service() calls, then Update_All's restart if the flag is set."""
        self.t += ms; self.e.set_ms(self.t)
        for _ in range(2):
            self.e.call("p51_service()")
        self.collect()
        if self.flag():
            self.restart()

    def restart(self):
        self.e.w8("protocol_flags", self.e.r8("protocol_flags") & ~CHANGE)
        if self.e.r8("protocol") == PROTO_SGF22:
            self.e.call("SGF22_init()")                     # another protocol's init is not this image's concern:
        self.restarts += 1                                 # the restart itself is what is counted
        self.collect()

    def collect(self):
        while b"\n" in self.e.out:
            l, _, rest = bytes(self.e.out).partition(b"\n"); self.e.out = bytearray(rest)
            l = l.decode("latin-1").strip()
            if l.startswith("Z,"): self.lines.append(l)

    def send(self, *bodies, seqs=None, passes=3):
        """Put the framed lines in the USB receive buffer as ONE chunk, then run idle passes."""
        n0 = len(self.lines)
        self.e.rx += b"".join(frame(b).encode() + b"\r\n" for b in bodies)
        for _ in range(passes):
            self.service_pass()
        return self.lines[n0:]

    def codes(self, lines): return [l.split(",")[3] for l in lines]


def arm_validate(m, preset="RX04", seq0=1):
    m.send(f"{seq0} HELLO"); m.send(f"{seq0+1} ARM n1 60 PMRF"); m.send(f"{seq0+2} SET preset {preset}")
    v = m.send(f"{seq0+3} VALIDATE")
    return v[-1].split(",")[3].rsplit("_", 1)[1]


def case_f001(elf, nm):
    """§3: 'An APPLY whose restart has not yet happened is cancelled without any restart.'"""
    out = {}
    for rev in ("STOP", "DISARM", "HELLO"):
        m = Module(elf, nm); h = arm_validate(m); r0 = m.restarts
        m.e.rx += (frame(f"5 APPLY {h}") + "\r\n" + frame(f"6 {rev}") + "\r\n").encode()
        m.t += 10; m.e.set_ms(m.t); m.e.call("p51_service()"); m.e.call("p51_service()"); m.collect()
        pending = m.flag()                                  # what Update_All() would act on right now
        m.service_pass(); m.service_pass()
        out[rev] = {"replies": m.codes(m.lines[-2:]), "flag_pending_after_pass": pending,
                    "restarts_caused": m.restarts - r0, "contract_holds": not pending and m.restarts == r0}
    return out


def case_f002(elf, nm):
    """Control must act only on SGF22/F35 (the only protocol whose restart consults the presets)."""
    m = Module(elf, nm, protocol=PROTO_BAYANG, sub=0); r0 = m.restarts
    h = arm_validate(m); a = m.send(f"5 APPLY {h}")
    return {"protocol": "Bayang(14)", "replies": m.codes(m.lines), "apply": m.codes(a),
            "restarts_caused": m.restarts - r0, "contract_holds": m.restarts == r0 and not any("APPLIED" in c for c in m.codes(a))}


def case_f003(elf, nm):
    """A replay must not present state that is no longer current."""
    m = Module(elf, nm); h = arm_validate(m)
    first = m.send(f"5 APPLY {h}")
    m.service_pass(); m.service_pass()
    replay = m.send(f"5 APPLY {h}")
    st = m.send("6 STATUS")
    f = lambda l: dict(kv.split("=", 1) for kv in l.rpartition("*")[0].split(",")[4:])
    cur, rep = f(st[-1]), f(replay[-1])
    return {"first": first[-1], "replay": replay[-1], "status": st[-1], "epoch_now": m.epoch(),
            "replay_fields": {k: rep[k] for k in ("exp", "cfg", "e")}, "current_fields": {k: cur[k] for k in ("exp", "cfg", "e")},
            "contract_holds": all(rep[k] == cur[k] for k in ("exp", "cfg", "e"))}


def case_bind_between(elf, nm):
    """Bind starts at the radio after APPLY but before the restart runs: the radio's bind must win, and
    control must end (REVOKED_BIND), with the bind's own restart only."""
    m = Module(elf, nm); h = arm_validate(m)
    m.e.rx += (frame(f"5 APPLY {h}") + "\r\n").encode()
    m.t += 10; m.e.set_ms(m.t); m.e.call("p51_service()"); m.collect()
    m.set_binding(True)                                    # radio pressed Bind in the same idle pass
    m.e.call("p51_service()"); m.collect()
    pending = m.flag(); r0 = m.restarts
    m.service_pass(); m.service_pass()
    st = m.send("6 STATUS")
    return {"flag_pending": pending, "restarts": m.restarts - r0, "status": m.codes(st),
            "unsolicited": [c for c in m.codes(m.lines) if c.startswith("REVOKED")]}


def case_reconnect_stale(elf, nm):
    """Bytes queued before the host vanished are processed after reconnect (IV-F012), with this USB stub model.
    Whether libmaple's CDC buffer survives a reconnect is a separate (source) question."""
    m = Module(elf, nm); arm_validate(m); m.send("5 STOP")
    m.e.rx += (frame("6 ARM n2 60 PMRF") + "\r\n").encode()   # host wrote, then vanished before the module read it
    m.e.host = False; m.service_pass(); m.service_pass()
    m.e.host = True; m.service_pass(); m.service_pass()
    return {"after_reconnect": m.codes(m.lines[-2:]), "stale_line_executed": any("ARMED" in c for c in m.codes(m.lines[-2:]))}


def case_reconnect_new_host(elf, nm):
    """The race found by the IV differential: stale bytes from the old host, then a new host whose first lines arrive
    right after it attaches. Stale lines must not run; the new host's lines must."""
    m = Module(elf, nm); arm_validate(m); m.send("5 STOP")
    m.e.rx += (frame("6 ARM n2 60 PMRF") + "\r\n").encode()     # old host's last write, never read
    m.e.host = False; m.service_pass(); m.service_pass()           # module runs on with no host
    m.e.host = True
    m.e.rx += (frame("1 HELLO") + "\r\n" + frame("2 CAPS") + "\r\n").encode()   # new host writes immediately
    n0 = len(m.lines); m.service_pass(); m.service_pass(); m.service_pass()
    c = m.codes(m.lines[n0:])
    return {"after_reconnect": c, "stale_executed": any("ARMED" in x for x in c),
            "new_host_served": "SESSION" in c and any(x.startswith("CAPS;") for x in c),
            "contract_holds": not any("ARMED" in x for x in c) and "SESSION" in c and any(x.startswith("CAPS;") for x in c)}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--elf", required=True); ap.add_argument("--nm", required=True)
    ap.add_argument("--json")
    a = ap.parse_args()
    res = {}
    for name, f in (("IV-F001", case_f001), ("IV-F002", case_f002), ("IV-F003", case_f003),
                    ("bind_between_apply_and_restart", case_bind_between), ("IV-F012_stub", case_reconnect_stale), ("IV-F012_new_host", case_reconnect_new_host)):
        res[name] = f(a.elf, a.nm)
        print(name, json.dumps(res[name])[:400])
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
