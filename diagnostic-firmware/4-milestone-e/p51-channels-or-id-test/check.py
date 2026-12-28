#!/usr/bin/env python3
"""Check the compiled test image against the published e3 image, in emulation (radio chip and aircraft are modelled).

    NM=<arm-none-eabi-nm> python3 check.py <checkout at c9e341a67a8a6832c2eb080fbc1dca060c267aef> <test elf>

Receiver numbers 0 to 9 must send exactly what e3 sends, on a radio bind and without one. 10 to 12 must bind like RX 1
(A0 on channel 28, 14 A1) with their own ID, then fly on the expected channels. 12 is 41000F on
the channels of RX 1. Expected values are derived here."""
import sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "milestone-e/tests"))
import test_milestone_e as T  # noqa: E402

ELF = sys.argv[2]
ROWS = [[12, 42, 27, 57], [15, 45, 30, 61], [18, 49, 33, 65], [21, 52, 36, 68], [24, 55, 39, 71]]


def trace(elf, rx, bind):
    r, b = T.mk(elf, rx=rx)
    if bind:
        r.radio("model", bind=True); r.pass_()
    frames, periods = T.rf(b, 140 if bind else 60)
    return frames, periods, [dict(t) for t in b.trace]


def address(i):
    c = 0
    for x in b"\x55" + i:
        c ^= x
        for _ in range(8):
            c = (c << 1 ^ 7) & 255 if c & 128 else c << 1
    return b"\x55" + i + bytes([c])


for rx in range(10):
    for bind in (True, False):
        old, new = trace(T.E1, rx, bind), trace(ELF, rx, bind)
        assert old[0], (rx, bind, "no frames")
        assert old[:2] == new[:2], (rx, bind, "differs from e3")
print("RX 0-9: same frames and timing as e3, with and without bind")

ref = trace(ELF, 1, True)
seen = {}
for rx, ident in ((1, "090013"), (5, "41000F"), (10, "09000B"), (11, "410017"), (12, "41000F")):
    i = bytes.fromhex(ident)
    s = sum(i) & 255
    assert s & 3 == 0                                       # plain order, so the row is the channel list
    hops = ROWS[3 if rx == 12 else s % 5]
    _, periods, tr = trace(ELF, rx, True)
    kinds = Counter(t["kind"] for t in tr)
    assert periods == ref[1] and kinds == Counter(t["kind"] for t in ref[2]) and kinds["A1"] == 14, (rx, kinds)
    for t in tr:
        if t["kind"] != "FL":
            assert t["ch"] == 28 and t["plain"][10:] == ident.lower(), (rx, t)
    fl = [t for t in tr if t["kind"] == "FL"]
    assert [t["ch"] for t in fl[:8]] == [h for h in hops for _ in (0, 1)], rx
    assert [t["plain"] for t in fl] == [t["plain"] for t in ref[2] if t["kind"] == "FL"], (rx, "sticks differ from RX 1")
    r, _ = T.mk(ELF, rx=rx); c = T.Ctl(r); c("HELLO"); cfg = c.cfg()
    assert cfg["address"].upper() == address(i).hex().upper() and cfg["hops"] == hops, (rx, cfg)
    seen[rx] = hops
    print(f"RX {rx}: ID {ident}, address {cfg['address']}, channels {hops}, {dict(kinds)}")
assert seen[10] == seen[5] and seen[11] == seen[12] == seen[1]
print("PASS")
