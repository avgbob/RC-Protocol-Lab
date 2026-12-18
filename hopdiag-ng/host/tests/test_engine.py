#!/usr/bin/env python3
"""Functional tests of the HOPDIAG-NG engine and profile compiler (host only).
  test_engine.py UNIT_HOST_BINARY
Covers: every interpreter operation, compiler rejections, decoder rejections (binary), deterministic scheduling,
3.4.1 frozen-gap chunking, channel masks (suppress / keep / anchor / slot limit), and the motor safety gate."""
import copy
import json
import os
import struct
import subprocess
import sys
import tempfile
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import hdprof  # noqa: E402

UNIT = sys.argv[1]
TMP = tempfile.mkdtemp()
fails = 0


def check(cond, what):
    global fails
    print(("ok   " if cond else "FAIL ") + what)
    fails += not cond


def base(programs, states, regs=(), tables=None, caps=("tx", "rx", "tx_complete", "resend", "variant1", "wake")):
    return {"format": "hdng-profile/1", "id": "unit", "backend": {"family": "sim_raw", "capabilities": list(caps)},
            "nhops": 4, "init_prog": "init", "programs": programs, "states": states, "registers": list(regs),
            "tables": tables or {}, "crc": [{"poly": 7}]}


def build(src):
    blob, _ = hdprof.compile_profile(src)
    path = os.path.join(TMP, "p%d.hdp" % abs(hash(json.dumps(src, sort_keys=True))))
    open(path, "wb").write(blob)
    return path, blob


def run(path, n, *script, family=0, caps=0xFF):
    r = subprocess.run([UNIT, path, str(family), str(caps), str(n)] + list(script), capture_output=True, text=True)
    if r.returncode not in (0, 3):
        print(r.stdout[-2000:], r.stderr[-2000:])
        raise SystemExit("unit_host crashed")
    lines = r.stdout.splitlines()
    regs = next((bytes.fromhex("".join(l.split()[1:])) for l in lines if l.startswith("R ")), None)
    return lines, regs


IDLE = [{"name": "S0", "kind": "idle", "d1": 1000, "next": "S0"}]

# ---------------------------------------------------------------- 1. interpreter operations
alu = base({"init": [
    "ldi r0, 200", "ldi r1, 100", "add r2, r0, r1", "addi r3, r0, 99", "sub r4, r1, r0",
    "and r5, r0, r1", "andi r6, r0, 0x0F", "or r7, r0, r1", "ori r8, r1, 0x80", "xor r9, r0, r1", "xori r10, r0, 0xFF",
    "ldi r11, 0x81", "shli r12, r11, 1", "shri r13, r11, 4", "modi r14, r0, 7", "muli r15, r11, 3",
    "ldi r16, 0", "dec r16", "ldi r17, 2", "lut r18, r17, tab", "ldi r19, 9", "lut r20, r19, tab",
    "ldi r21, 1", "ldi r22, 0", "ldi r23, 11", "ldi r24, 22", "cmov r23, r21, r24", "ldi r25, 33", "cmov r25, r22, r24",
    "cmpeq r26, r0, r0", "cmpeqi r27, r1, 101", "cmplti r28, r1, 101", "cmpgei r29, r1, 100",
    "ldi r30, 0x55", "ldi r31, 0x2F", "ldi r32, 0", "ldi r33, 0x6A", "crc8 r34, r30, 4, 0",
    "ldi r35, 1", "skipz r22, z1", "ldi r35, 2", "z1:", "ldi r36, 1", "skipnz r21, z2", "ldi r36, 2", "z2:",
    "call sub1", "ldi r38, 3", "ldi r39, 1", "hops r38, r39, rows",
    "ch8 r40, ail", "ch8 r41, thr", "chpos r42, ail", "swb r43, ch5", "chgt r44, ail, 1",
    "goto S0"], "sub1": ["ldi r37, 0xC3"]},
    IDLE, tables={"tab": [5, 6, 7, 8], "rows": list(range(100, 120)), "perm": [0, 1, 2, 3, 0, 3, 1, 2]})


def crc8(d, poly=7):
    c = 0
    for b in d:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ poly) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


p, _ = build(alu)
_, R = run(p, 0)
exp = {2: 44, 3: 43, 4: 156, 5: 200 & 100, 6: 200 & 15, 7: 200 | 100, 8: 100 | 0x80, 9: 200 ^ 100, 10: 200 ^ 255,
       12: 0x02, 13: 0x08, 14: 200 % 7, 15: (0x81 * 3) & 0xFF, 16: 255, 18: 7, 20: 0, 23: 22, 25: 33, 26: 1, 27: 0,
       28: 1, 29: 1, 34: crc8([0x55, 0x2F, 0, 0x6A]), 35: 1, 36: 1, 37: 0xC3, 40: 128, 41: 0, 42: 1, 43: 0, 44: 0}
for k, v in exp.items():
    check(R[k] == v, "op result r%d = %d (expected %d)" % (k, R[k], v))
# HOPS: row 3, perm 1 = [0,3,1,2] -> rows[12+0], rows[12+3], rows[12+1], rows[12+2]: checked through the CH events below
hop_prog = base({"init": ["ldi r38, 3", "ldi r39, 1", "hops r38, r39, rows", "goto S0"],
                 "s": ["mov hopidx, r21", "addi r21, r21, 1", "andi r21, r21, 3", "stb 0, r21"]},
                [{"name": "S0", "kind": "send", "prog": "s", "len": 1, "d1": 1000, "next": "S0"}],
                tables={"rows": list(range(100, 120)), "perm": [0, 1, 2, 3, 0, 3, 1, 2]})
p, _ = build(hop_prog)
lines, _ = run(p, 4)
chs = [int(l.split()[2]) for l in lines if " CH " in l]
check(chs == [112, 115, 113, 114], "HOPS row 3 permutation [0,3,1,2] -> channels %s" % chs)

# ---------------------------------------------------------------- 2. compiler rejections
def rejects(mut, what, frag):
    src = copy.deepcopy(alu)
    mut(src)
    try:
        hdprof.compile_profile(src)
        check(False, "compiler rejects: %s" % what)
    except hdprof.ProfileError as e:
        check(frag in str(e), "compiler rejects: %s (%s)" % (what, e))


rejects(lambda s: s["programs"]["init"].insert(0, "z0:") or s["programs"]["init"].append("skipz r0, z0"),
        "backward skip (programs never loop)", "forward")
rejects(lambda s: s["programs"]["init"].append("jump r0"), "unknown operation", "unknown operation")
rejects(lambda s: s["programs"]["init"].append("ldi r64, 1"), "register out of range", "out of range")
rejects(lambda s: s["programs"]["init"].append("ldi rxlen, 1"), "write to a read-only register", "read-only")
rejects(lambda s: s["programs"]["init"].append("ldi r0, 256"), "immediate out of range", "out of range")
rejects(lambda s: s["programs"]["init"].append("goto NOWHERE"), "unknown state", "unknown state")
rejects(lambda s: s["programs"]["init"].append("lut r0, r1, missing"), "unknown table", "unknown table")
rejects(lambda s: s.update(states=[{"name": "S0", "kind": "resend", "d1": 100, "next": "S0"}],
                           backend={"family": "sim_raw", "capabilities": ["tx"]}),
        "state needs an undeclared capability", "capabilities")
rejects(lambda s: s["programs"].update(big=["ldi r0, 1"] * 97), "program longer than 96 instructions", "> 96")
rejects(lambda s: s.update(backend={"family": "quantum"}), "unknown backend family", "family")

# ---------------------------------------------------------------- 3. decoder rejections (binary)
p, blob = build(alu)


def patched(off, val, fix_crc=True, val2=None):
    b = bytearray(blob)
    b[off] = val
    if val2 is not None:
        b[off + 1] = val2
    if fix_crc:
        struct.pack_into("<I", b, 8, zlib.crc32(bytes(b[12:])) & 0xFFFFFFFF)
    path = os.path.join(TMP, "patched.hdp")
    open(path, "wb").write(b)
    return path


def code_of(lines):
    return next((int(l.split()[1]) for l in lines if l.startswith("E ")), 0)


prog_off = 128 + sum(1 + len(v) for v in alu["tables"].values()) + 1     # first instruction of program 0
check(code_of(run(patched(0, 0x00), 0)[0]) == 1, "decoder: bad magic -> HD_E_MAGIC")
check(code_of(run(patched(4, 2), 0)[0]) == 2, "decoder: format 2 -> HD_E_FORMAT")
check(code_of(run(patched(6, blob[6] ^ 1), 0)[0]) == 3, "decoder: wrong length -> HD_E_LENGTH")
check(code_of(run(patched(60, 0x77, fix_crc=False), 0)[0]) == 4, "decoder: payload changed, CRC not -> HD_E_CRC")
check(code_of(run(p, 0, family=1)[0]) == 15, "decoder: backend family mismatch -> HD_E_FAMILY")
check(code_of(run(p, 0, caps=0x01)[0]) == 13, "decoder: backend lacks a declared capability -> HD_E_CAPS")
check(code_of(run(patched(prog_off, 200), 0)[0]) == 8, "decoder: unknown opcode -> HD_E_OPCODE")
check(code_of(run(patched(prog_off + 1, 64), 0)[0]) == 6, "decoder: register 64 -> HD_E_REG")
# a skip whose target is past the program end
sk = base({"init": ["skipz r0, e", "ldi r1, 1", "e:", "goto S0"]}, IDLE)
_, sb = build(sk)
b = bytearray(sb); po = 128 + 1; b[po + 2] = 50
struct.pack_into("<I", b, 8, zlib.crc32(bytes(b[12:])) & 0xFFFFFFFF); open(os.path.join(TMP, "sk.hdp"), "wb").write(b)
check(code_of(run(os.path.join(TMP, "sk.hdp"), 0)[0]) == 9, "decoder: skip beyond the program end -> HD_E_SKIP")
st_off = len(blob) - 20
check(code_of(run(patched(st_off + 4, 9), 0)[0]) == 10, "decoder: next state out of range -> HD_E_STATE")
check(code_of(run(patched(st_off + 8, 5, val2=0), 0)[0]) == 11, "decoder: delay 5 us -> HD_E_DELAY")

# ---------------------------------------------------------------- 4. deterministic scheduling, 3.4.1 gaps, masks
tour = base({"init": ["ldi r38, 0", "ldi r39, 0", "hops r38, r39, rows", "goto S0"],
             "s": ["mov hopidx, r21", "stb 0, r22", "addi r22, r22, 1", "addi r21, r21, 1", "andi r21, r21, 3", "mov tourpos, r21"]},
            [{"name": "S0", "kind": "send", "flags": ["maskable"], "prog": "s", "len": 1, "d1": 4000, "next": "S0",
              "alt": "S0", "period": 4000}],
            tables={"rows": [40, 10, 30, 20], "perm": [0, 1, 2, 3]})
p, _ = build(tour)
a, _ = run(p, 40)
b2, _ = run(p, 40)
check(a == b2, "two identical runs give identical event streams (determinism)")


def gap341(us):
    """3.4.1 chunking (F35_hopdiag_core.h slot_plan), reimplemented: [(chunk_us, wake)]"""
    out, pend, wake = [], us, 0
    while pend or wake:
        if pend:
            ch = (pend - 6000 if pend - 30000 < 6000 else 30000) if pend > 30000 else pend
            pend -= ch
            w = False
            if not pend:
                if ch > 5000:
                    wake = 5000; ch -= 5000
                else:
                    w = True
        else:
            ch, wake, w = wake, 0, True
        out.append((ch, w))
    return out


allok = True
for g in (1000, 2000, 4000, 5000, 6000, 12000, 30000, 31000, 35000, 36000, 41000, 64000, 100000, 123000):
    lines, _ = run(p, 30, "2:gap:%d" % g)
    # events after the gap request: the gap starts before the next send with tour position 0 (here: callback 4)
    seq, wakes, started = [], [], False
    for l in lines:
        w = l.split()
        if w[1] == "MODE" and w[2] == "0" and not started:
            started = True
            continue
        if started and w[1] == "WAKE":
            wakes.append(len(seq))
        if started and w[1] == "D":
            seq.append(int(w[2]))
            if sum(seq) >= g:
                break
    exp_g = gap341(g)
    got = [(d, i in wakes) for i, d in enumerate(seq)]
    allok &= got == exp_g
    if got != exp_g:
        print("  gap %d: got %s expected %s" % (g, got, exp_g))
check(allok, "frozen-gap chunks and wake chunk equal the 3.4.1 rule for 14 gap lengths (whole ms, as 3.4.1)")
lines, _ = run(p, 12, "2:gap:5999")
dl = [int(l.split()[2]) for l in lines if l.split()[1] == "D"]
check(5000 in dl and 999 not in dl and min(dl) >= 20, "a 5999 us request is a 5 ms gap (whole ms), no callback below 20 us")
lines, _ = run(p, 12, "2:gap:41000")
sent = [int(l.split()[-1], 16) for l in lines if " SEND " in l]
check(sent == list(range(len(sent))), "frozen gap: the packet counter does not advance (schedule frozen)")
first_gap = next(i for i, l in enumerate(lines) if l.split()[1:3] == ["MODE", "0"])
sends_before = sum(1 for l in lines[:first_gap] if " SEND " in l)
check(sends_before == 4, "gap starts at the next tour start (tour position 0), after %d sends" % sends_before)

# masks: hops [40,10,30,20] -> ranks [3,0,2,1]
def sent_channels(lines):
    """channel in force at each SEND (the last CH event before it)"""
    out, cur = [], None
    for l in lines:
        w = l.split()
        if w[1] == "CH":
            cur = int(w[2])
        elif w[1] == "SEND":
            out.append(cur)
    return out


sc = sent_channels(run(p, 40)[0])
check(sc == [40, 10, 30, 20] * 10, "no mask: all 40 sent over the 4 channels in order")
sc = sent_channels(run(p, 40, "0:mask:1:0x01:0")[0])
check(10 not in sc and len(sc) == 30, "mask suppress rank 0 (lowest channel): channel 10 never transmitted, 30 of 40 sent")
sc = sent_channels(run(p, 40, "0:mask:2:0x05:0")[0])
check(set(sc) == {10, 30} and len(sc) == 20, "mask keep ranks 0 and 2 (retain-two): only 10 and 30 sent")
sc = sent_channels(run(p, 40, "0:mask:2:0x08:0")[0])
check(set(sc) == {40} and len(sc) == 10, "mask keep rank 3 (retain-one): only the highest channel 40 sent")
lines, _ = run(p, 40, "0:mask:5:0:8")
check(sum(" SEND " in l for l in lines) == 32, "advancing blackout of 8 slots then normal: 32 of 40 sent")
lines, _ = run(p, 8, "0:mask:1:0x01:0")
check(sum(" D 4000" in l for l in lines) == 8, "suppressed slots keep the slot period (advancing schedule)")

# anchor tracking: replies counted per channel rank; keep-anchor (retain-one on the anchor) / suppress-anchor
anc = base({"init": ["ldi r38, 0", "ldi r39, 0", "hops r38, r39, rows", "goto S0"],
            "s": ["mov hopidx, r21", "stb 0, r22", "addi r22, r22, 1", "addi r21, r21, 1", "andi r21, r21, 3",
                  "mov tourpos, r21"]},
           [{"name": "S0", "kind": "send", "flags": ["maskable"], "prog": "s", "len": 1, "d1": 1000, "next": "L",
             "alt": "S0", "period": 4000},
            {"name": "L", "kind": "listen", "len": 1, "d1": 3000, "period": 4000, "next": "S0"}],
           tables={"rows": [40, 10, 30, 20], "perm": [0, 1, 2, 3]})
p, _ = build(anc)
def after_callback(lines, k):
    """lines from callback k on (k-th 'D' line ends callback k-1)"""
    d = [i for i, l in enumerate(lines) if len(l.split()) > 1 and l.split()[1] == "D"]
    return lines[d[k - 1] + 1:]


lines, _ = run(p, 160, "80:mask:4:0:0")
anchor = int(next(l for l in lines if l.startswith("M ")).split()[1])     # anchor frozen when the mask was set
ranks = {40: 3, 10: 0, 30: 2, 20: 1}
sc_after = sent_channels(after_callback(lines, 80))
check(anchor != 255 and set(sc_after) == {c for c, r in ranks.items() if r == anchor},
      "keep-anchor: after the mask only the anchor channel (rank %d) is transmitted" % anchor)
lines, _ = run(p, 160, "80:mask:3:0:0")
anchor = int(next(l for l in lines if l.startswith("M ")).split()[1])
sc_after = sent_channels(after_callback(lines, 80))
check({ranks[c] for c in sc_after} == {0, 1, 2, 3} - {anchor}, "suppress-anchor: every channel but the anchor")

# ---------------------------------------------------------------- 5. motor safety gate (firmware build of the engine)
gate = base({"init": ["goto S0"], "s": ["ch8 r0, thr", "stb 0, r0", "ch8 r1, ail", "stb 1, r1"]},
            [{"name": "S0", "kind": "send", "prog": "s", "len": 2, "d1": 20000, "next": "S0"}])
p, _ = build(gate)


def thr_bytes(lines):
    return [int(l.split()[-2], 16) for l in lines if " SEND " in l]


lines, _ = run(p, 10)
check(set(thr_bytes(lines)) == {0}, "no INIT window: throttle 2000 (full) is sent as 0")
lines, _ = run(p, 10, "1:motors_off", "2:init:51")
check("INIT 0" in lines and set(thr_bytes(lines)) == {0}, "INIT refused while the radio throttle is high")
lines, _ = run(p, 10, "0:thr:204", "2:init:51")
check("INIT 0" in lines, "INIT refused without the motors-disconnected confirmation")
lines, _ = run(p, 40, "0:ms:1000", "0:thr:204", "1:motors_off", "2:init:200", "4:thr:2000")
tb = thr_bytes(lines)
# window opened at the clock of callback 1 (2 s), so it closes before callback 16 (17 s); throttle high from callback 4
check("INIT 1" in lines and max(tb) == 51 and tb.count(51) == 12 and tb[16:] == [0] * (len(tb) - 16),
      "INIT window: request 200 capped to 51, open 15 s (51 sent at callbacks 4..15), then 0")
lines, _ = run(p, 60, "0:ms:1000", "0:thr:204", "1:motors_off", "2:init:30", "40:init:30")
check(lines.count("INIT 1") == 1 and lines.count("INIT 0") == 1, "one confirmation opens one window only")
lines, _ = run(p, 40, "0:ms:1000", "0:thr:204", "1:motors_off", "35:init:30")
check("INIT 0" in lines, "confirmation older than 30 s is refused")
lines, _ = run(p, 10, "0:thr:204", "1:motors_off", "2:init:51", "3:thr:2000")
ail = [int(l.split()[-1], 16) for l in lines if " SEND " in l]
check(set(ail) == {128}, "non-motor controls pass unchanged (aileron centre 128)")

print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
