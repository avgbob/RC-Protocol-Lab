#!/usr/bin/env python3
"""IRX4 receive-only firmware, CYRF6936 DSM bind capture (preset dsmbind, ported from mpm-bench / DIY-Multiprotocol DSM.ino).
Runs the firmware core against the register-level simulator. Checks: only frames spread with the public bind code, on the
tuned channel, are received and emitted raw; a frame with another code is not; nothing in the path can transmit (the
simulator's safety oracle aborts on any TX register state, including a PA setting); the preset is refused on other chips and
packet capture without it stays refused. SIMULATION ONLY: not evidence about hardware."""
import os, shutil, subprocess, sys, tempfile

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FW = os.path.join(os.path.dirname(H), "firmware", "irx4_rx")
CC = shutil.which("cc") or shutil.which("gcc")
if not CC:
    print("SKIPPED: no C compiler"); sys.exit(0)
fails = 0
def check(c, m):
    global fails
    print(("ok   " if c else "FAIL ") + m); fails += 0 if c else 1

BIND_CODE = bytes.fromhex("d7a154b15e89ae86")
OTHER_CODE = bytes.fromhex("03bc6e8aefbdfef8")      # PN row 0, column 0: a data code, not the bind code


def bind_packet(tx_id):
    """a DSM bind frame as upstream's receiver validates it: ID twice, two running checksums (DSM_Rx_cyrf6936.ino)"""
    p = bytearray(16)
    p[0:4] = bytes(0xFF ^ b for b in tx_id); p[4:8] = p[0:4]
    p[8:14] = bytes([0x01, 0x07, 0xA2, 0x00, 0x00, 0x00])[:6]
    s = 384 - 0x10 + sum(p[0:8]); p[8] = 0; p[9] = 0
    p[8], p[9] = (s >> 8) & 0xFF, s & 0xFF
    s += sum(p[8:14]); p[14], p[15] = (s >> 8) & 0xFF, s & 0xFF
    return bytes(p)


def valid(p):
    s = 384 - 0x10 + sum(p[0:8])
    if p[8] != (s >> 8) & 0xFF or p[9] != s & 0xFF:
        return False
    s += sum(p[8:14])
    return p[14] == (s >> 8) & 0xFF and p[15] == s & 0xFF and p[0:4] == p[4:8]


with tempfile.TemporaryDirectory() as T:
    exe = os.path.join(T, "hdrx_sim")
    subprocess.run([CC, "-O2", "-Wall", "-Wextra", "-Werror", "-std=c99", "-o", exe, os.path.join(FW, "hdrx.c"),
                    os.path.join(FW, "sim", "hdrx_sim.c")], check=True)
    pk = bind_packet(bytes([0x12, 0x34, 0x56, 0x78]))
    check(valid(pk), "test frame passes upstream's bind validity rule")
    air = os.path.join(T, "air.txt")
    with open(air, "w") as f:
        for i in range(40):
            t = 80000 + i * 14000                 # 192 bits at 15.625 kbit/s = 12.3 ms on air
            code = OTHER_CODE if i % 4 == 3 else BIND_CODE
            ch = 21 if i % 5 == 4 else 13
            bits = code + (pk if (code == BIND_CODE and ch == 13) else bind_packet(bytes([0xAA, 0xBB, 0xCC, i])))
            f.write("%d %d 15625 -50 %d %s\n" % (t, ch, 8 * len(bits), bits.hex()))
    script = "chip cyrf6936\npreset dsmbind\nch 13\nrxraw 16 90\n"
    import time
    q = subprocess.Popen([exe, air], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         env=dict(os.environ, HDRX_SIM_SPEED="200"))
    q.stdin.write(script.encode()); q.stdin.flush()
    time.sleep(4.5)                                   # about 0.9 s of virtual time: the frames are on air 80..640 ms
    o, e = q.communicate(b"stop\n", timeout=300)
    out = [l for l in o.decode().splitlines() if not l.startswith("#tick")]
    check(q.returncode == 0 and "!TX" not in e.decode(), "no transmit state reached (exit %d)" % q.returncode)
    check("guard=0" in e.decode(), "guard counter 0")
    check(any(l.startswith("@ok preset=dsmbind") for l in out), "preset accepted on the cyrf6936")
    raws = [l for l in out if l.startswith("@raw ")]
    got = [bytes.fromhex(l.split()[3]) for l in raws]
    check(len(raws) >= 5, "bind frames received (%d)" % len(raws))
    check(all(g == pk for g in got), "every emitted frame is the bind frame, byte for byte")
    check(all(" 13 " in l and "code=dsmbind" in l for l in raws), "frames tagged with the channel and the code")
    expected_max = sum(1 for i in range(40) if i % 4 != 3 and i % 5 != 4)
    check(len(raws) <= expected_max, "no frame with another code or channel (%d <= %d)" % (len(raws), expected_max))

    for scr, want in (("chip nrf24\npreset dsmbind\n", "@err preset dsmbind is cyrf6936 only"),
                      ("chip cyrf6936\nch 13\nrxraw 16 90\n", "@err sync not set"),
                      ("chip cyrf6936\npreset dsmbind\nchip cyrf6936\nrxraw 16 90\n", "@err sync not set"),
                      ("chip cyrf6936\npreset dsmbind\nrxraw 20 90\n", "@err len cyrf6936")):
        p = subprocess.run([exe, air], input=scr.encode(), capture_output=True, timeout=300, env=dict(os.environ, HDRX_SIM_SPEED="400"))
        check(any(l.startswith(want) for l in p.stdout.decode().splitlines()) and p.returncode == 0,
              "refused: %s" % scr.strip().replace("\n", " | "))
print("FAILURES: %d" % fails); sys.exit(1 if fails else 0)
