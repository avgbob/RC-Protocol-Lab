#!/usr/bin/env python3
"""Independent reference for the F35/P51 (SGF22 F35 subtype) identity derivation used by Milestone E.

Written from the RULE, not from the firmware source:
  * flight address = [0x55, id0, id1, id2, crc8(0x55, id0, id1, id2)], CRC-8 polynomial 0x07, init 0x00, no reflection;
  * selector s = (id0 + id1 + id2) mod 256; hop row = s mod 5; traversal order = s & 3;
  * SGF22 hop table (5 rows x 4 channels, 2400 + n MHz) and the four traversal orders (positions in the row).
Evidence for the rule: stock F-35 transmitter captures (research/F35_SGF22_FINAL_20261217/EVIDENCE_MATRIX_FINAL_20261217.md,
entries S1, S2, R1-R4...) and, for the P-51, the stock channels 21/52/36/68 of identity 08 00 14 measured by the guided
transition study. This module is deliberately independent of the C code it checks (no shared tables are imported)."""

HOP_TABLE = (
    (12, 42, 27, 57),   # row 0  (0x0C 0x2A 0x1B 0x39)
    (15, 45, 30, 61),   # row 1
    (18, 49, 33, 65),   # row 2
    (21, 52, 36, 68),   # row 3
    (24, 55, 39, 71),   # row 4
)
ORDERS = ((0, 1, 2, 3), (0, 3, 1, 2), (0, 2, 1, 3), (0, 3, 2, 1))
ORDER_NAMES = ("table", "descending", "ascending", "table-reversed")


def crc8(data, poly=0x07, init=0x00):
    c = init
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ poly) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def derive(id0, id1, id2, addr0=0x55):
    s = (id0 + id1 + id2) & 0xFF
    row, order = s % 5, s & 3
    hops = tuple(HOP_TABLE[row][i] for i in ORDERS[order])
    addr = (addr0, id0, id1, id2, crc8((addr0, id0, id1, id2)))
    return {"addr": addr, "selector": s, "row": row, "order": order, "hops": hops}


def bind_packet(kind, addr):
    """A0/A1 bind packets: 5 header bytes, then the three identity bytes (addr[1..3])."""
    head = (0xA0, 0x09, 0x0B, 0x81, 0x00) if kind == "A0" else (0xA1, 0, 0, 0, 0)
    return bytes(head) + bytes(addr[1:4])


if __name__ == "__main__":
    import sys
    for a in sys.argv[1:]:
        b = bytes.fromhex(a)
        d = derive(*b)
        print(a, "addr", bytes(d["addr"]).hex(), "row", d["row"], "order", ORDER_NAMES[d["order"]], "hops", d["hops"])
