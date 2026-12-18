#!/usr/bin/env python3
"""Blind XN297 discovery on simulated raw captures (simulation, labelled as such).
Air frames are produced by mpm-v2's own frame.c encoder from the PRODUCTION driver's event trace (oracle_host),
so the F35 is ground truth only here, in the test; the discovery code receives raw bytes and a channel number.
  test_discovery.py ORACLE_HOST_BINARY      (MPMV2_DIR must point at the pinned mpm-v2 checkout)"""
import os
import random
import subprocess
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(H, "..", "instruments"))
sys.path.insert(0, os.path.join(H, "..", "xn297probe"))
import xn297_discovery as xd  # noqa: E402
import xn297probe as xp  # noqa: E402
import f35_observe as fo  # noqa: E402   (ground truth for the check only)

fails = 0


def check(c, w):
    global fails
    print(("ok   " if c else "FAIL ") + w)
    fails += not c


def air_from_trace(trace: str):
    """(t_us, channel, air bytes after the preamble) for every packet the driver transmitted"""
    addr, ch, out = None, None, []
    for l in trace.splitlines():
        w = l.split()
        if len(w) < 2:
            continue
        if w[1] == "TXADDR":
            addr = bytes(int(x, 16) for x in w[2:])
        elif w[1] == "RFCH":
            ch = int(w[2])
        elif w[1] in ("TXE", "TX"):
            enh = w[1] == "TXE"
            pay = bytes(int(x, 16) for x in w[3 if enh else 2:])
            out.append((int(w[0]), ch, xp.encode(addr, enh, True, pay)))
    return out


def parked(frames, channel, rnd, air_len=48, corrupt=0.05, noise=0.2):
    """what a receiver parked on one channel captures: its channel's frames (some corrupted) plus noise captures"""
    recs, n = [], 0
    for t, ch, air in frames:
        if ch != channel:
            if rnd.random() < noise * 0.1:
                n += 1; recs.append((n, t, channel, bytes(rnd.getrandbits(8) for _ in range(air_len))))
            continue
        a = bytearray(air + bytes(rnd.getrandbits(8) for _ in range(air_len - len(air))))
        if rnd.random() < corrupt:
            a[rnd.randrange(len(air))] ^= 1 << rnd.randrange(8)
        n += 1
        recs.append((n, t, channel, bytes(a)))
    return recs


rnd = random.Random(20261218)
trace = subprocess.run([sys.argv[1], "5", "00002F6A", "1", "2500", "1", "3", "-1", "0", "0"],
                       capture_output=True, text=True, check=True).stdout
frames = air_from_trace(trace)
truth_addr, truth_hops = fo.flight_from_identity(0x2F, 0x00, 0x6A)
r = xd.discover(parked(frames, 28, rnd))
found = [a for a in r["addresses"] if a["status"] == "discovered"]
check([a["address"] for a in found] == ["c7953cbba5"] and found[0]["enhanced"],
      "parked on channel 28 through bind -> flight: one enhanced address recovered from the bits (bind address)")
check(set(found[0]["payload_lengths"]) == {8}, "bind channel frames: 8-byte payloads (A0, A1)")
r = xd.discover(parked(frames, truth_hops[0], rnd))
found = [a for a in r["addresses"] if a["status"] == "discovered"]
check([a["address"] for a in found] == [truth_addr.hex()],
      "parked on a flight channel: the flight address recovered from the bits (%s), not supplied" % truth_addr.hex())
check(found[0]["pids_seen"] != [] and set(found[0]["payload_lengths"]) == {9}, "flight frames: 9-byte payloads, PIDs seen")
r = xd.discover(parked(frames, 40, rnd))
check(r["addresses"] == [], "parked on an unused channel: nothing discovered from noise (no false address)")

# a standard-mode (no packet control field) link with an arbitrary address and varying payload
addr = bytes(rnd.getrandbits(8) for _ in range(4))
recs = []
for i in range(60):
    pay = bytes([i & 0xFF, rnd.getrandbits(8)]) + bytes(6)
    recs.append((i + 1, i * 5000, 50, xp.encode(addr, False, True, pay) + bytes(rnd.getrandbits(8) for _ in range(20))))
r = xd.discover(recs)
found = [a for a in r["addresses"] if a["status"] == "discovered"]
check(addr.hex() in [a["address"] for a in found],
      "standard mode, unknown 4-byte address %s: recovered; ambiguities reported %s" % (addr.hex(), [a["ambiguous_with"] for a in found][:1]))
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
