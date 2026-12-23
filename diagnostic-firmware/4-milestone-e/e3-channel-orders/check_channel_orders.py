#!/usr/bin/env python3
"""Check on the COMPILED images that each channel order puts the sticks where its name says.

    python3 check_channel_orders.py --repo <checkout at c9e341a67a8a6832c2eb080fbc1dca060c267aef> --nm <arm-none-eabi-nm> AETR=<elf>,<bin> TAER=<elf>,<bin> RETA=<elf>,<bin>

Needs unicorn 2.1.4 and pyelftools 0.33. For each image, in the Unicorn emulator, running the image's own machine code:
 1. setup() up to the radio reset: all channels start centred, and only the throttle channel starts at 0 (lowest);
 2. a serial channel frame from the radio goes through Update_All() and the F35 flight code. The four stick bytes of the
    flight packet are read back. Every stick is moved alone to 0, 25, 75 and 100 %, and 200 random stick positions follow.
    The expected packet comes from the order's name, not from the firmware;
 3. the channel-order field of the MULTI signature matches the name.
Not RF and not hardware: it is what the firmware asks the radio chip to send."""
import argparse, random, struct, sys
from pathlib import Path

ap = argparse.ArgumentParser(); ap.add_argument("--repo", required=True)
ap.add_argument("--nm", required=True); ap.add_argument("images", nargs="+")
a = ap.parse_args()
sys.path.insert(0, str(Path(a.repo).resolve() / "milestone-e/tests"))
from rf_trace_emu import TraceBoard, Radio  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_R0  # noqa: E402

LO, MID, HI = 204, 1024, 1844                                  # -100 %, centre, +100 % on the serial link
SIG = {"AETR": 0, "TAER": 17, "RETA": 18}                       # Binary_Signature.ino
PACKET = "TREA"                                                 # F35 flight packet, bytes 1 to 4


def level(v):                                                   # 204..1844 to 0..255, as convert_channel_8b does
    v = (((v << 2) + v) >> 5) - 32
    return max(0, min(255, v))


def startup(elf):
    b = TraceBoard(elf, a.nm); u = b.u
    b.u.hook_del(b.hook_handle)
    lo = b.sym["setup"]; hi = min(v for v in b.sym.values() if v > lo and v < 0x08020000)
    stop = b.sym["modules_reset()"]; hit = []; usb = b.sym["USBSerial::operator bool()"]
    u.mem_map(0x1FFFF000, 0x1000); u.mem_write(0x1FFFF7E0, struct.pack("<H", 128))      # flash size register of an STM32F103CB

    def code(uc, addr, size, _):
        if addr == stop: hit.append(1); uc.emu_stop()
        elif not lo <= addr < hi:
            uc.reg_write(UC_ARM_REG_R0, int(addr == usb)); uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    u.hook_add(UC_HOOK_CODE, code)
    u.reg_write(UC_ARM_REG_SP, 0x20004FF0); u.reg_write(UC_ARM_REG_LR, 0x0807FF01)
    u.emu_start(lo | 1, 0x0807FF00, count=2_000_000)
    assert hit, "setup() did not reach the radio reset"
    return list(struct.unpack("<16H", u.mem_read(b.sym["Channel_data"], 32)))


class Rig:
    def __init__(self, elf):
        self.b = b = TraceBoard(elf, a.nm); self.r = Radio(b, rx=0, autobind=False)
        for n in ("Update_Telem()",): b.stub[b.sym[n]] = (n, b._nop)
        b.call("F35_start_flight()")

    def send(self, ch):
        """One 26-byte channel frame for SGF22 / F35 / receiver 0, then the next flight packet."""
        b = self.b; bits = 0
        for i, v in enumerate(ch + [MID] * (16 - len(ch))): bits |= v << (11 * i)
        head = bytes([0x55, 0x01, 0x50, 0x02])                  # protocol 97 = 1 + 32*0 + 64 (byte 26), subtype 5
        buf = head + bits.to_bytes(22, "little") + bytes([0x40])
        cur = bytes([(buf[26] & 0xF0) | (buf[0] & 0x0F), buf[1], buf[2]])
        u = b.u; u.mem_write(b.sym["cur_protocol"], cur); u.mem_write(b.sym["rx_ok_buff"], buf); b.w8("rx_len", 27)
        b.w8("mode_select", 0); b.w8("NotBootChecking", 1)
        b.w8("protocol_flags", b.r8("protocol_flags") | 0x01)   # RX_FLAG
        b.call("Update_All()")
        assert not b.r8("protocol_flags") & 1, "the frame was not taken"
        n = len(b.trace)
        for _ in range(12):
            b.run_callbacks(1)
            if len(b.trace) > n: break
        t = b.trace[-1]; assert len(b.trace) > n and t["n"] == 18, t   # 9 payload bytes plus framing: a flight packet (bind packets have 8)
        return bytes(b.u.mem_read(b.sym["packet"], 9))


def check(order, elf, binary):
    init = startup(elf); t = order.index("T")
    assert init[t] == 0 and all(v == 1024 for i, v in enumerate(init) if i != t), init
    rig = Rig(elf); n = 0

    def one(sticks):
        nonlocal n
        p = rig.send([sticks[c] for c in order]); want = bytes(level(sticks[c]) for c in PACKET)
        assert p[1:5] == want, (order, sticks, p.hex(), want.hex()); n += 1
        return p
    rest = {"T": LO, "A": MID, "E": MID, "R": MID}
    assert one(rest)[1] == 0                                    # throttle stick down sends the lowest throttle
    for c in "TAER":
        for v in (LO, (LO + MID) // 2, (MID + HI) // 2, HI): one({**rest, c: v})
    rng = random.Random(1)
    for _ in range(200): one({c: rng.randint(LO, HI) for c in "TAER"})
    sig = Path(binary).read_bytes()[-24:].decode(); flags = int(sig[7:15], 16)
    assert flags >> 2 & 31 == SIG[order] and flags & ~0x7C == 0x1B81, sig
    print(f"{order}: PASS, {n} stick positions; start value: throttle on channel {t + 1} lowest, all others centred; "
          f"signature {sig}")


for item in a.images:
    order, files = item.split("=", 1); elf, binary = files.split(","); check(order, elf, binary)
