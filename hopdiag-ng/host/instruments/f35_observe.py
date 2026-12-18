#!/usr/bin/env python3
"""Passive F35 observation plans for an mpm-v2 bench (setup lines only; nothing transmitted).

  f35_observe.py bind                         setup to hear the bind exchange (A0/A1, acks) on channel 28
  f35_observe.py flight A0_PAYLOAD_HEX        from one captured A0 payload: flight address, hop channels and the
                                              per-channel setups (one instrument hears one channel at a time)

Identity arithmetic is the production V13 rule (Multiprotocol/SGF22_nrf24l01.ino, F35_set_hops /
F35_initialize_identity), written again here independently and checked against the oracle's reference table
in tests. Pattern after mpm-v2 tools/bench/xk_sniff.py (bind -> derived data address and channel).
"""
from __future__ import annotations

import sys

BIND_ADDR = bytes.fromhex("c7953cbba5")
BIND_CH = 28
XN_SETUP = "xn 1 1 0 0 1"        # CRC, scrambled, 1 Mbps, (force_nrf ignored), enhanced
ROWS = [[12, 42, 27, 57], [15, 45, 30, 61], [18, 49, 33, 65], [21, 52, 36, 68], [24, 55, 39, 71]]
ORDER = [[0, 1, 2, 3], [0, 3, 1, 2], [0, 2, 1, 3], [0, 3, 2, 1]]


def crc8_07(data: bytes) -> int:
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def flight_from_identity(id1: int, id2: int, id3: int):
    addr = bytes([0x55, id1, id2, id3])
    addr += bytes([crc8_07(addr)])
    s = (id1 + id2 + id3) & 0xFF
    row = ROWS[s % 5]
    hops = [row[ORDER[s & 3][i]] for i in range(4)]
    return addr, hops


def bind_setup(max_len: int = 9, fixed: bool = False) -> list[str]:
    return [XN_SETUP, "xaddr " + BIND_ADDR.hex(), "ch %d" % BIND_CH, "rx %d%s" % (max_len, " fixed" if fixed else "")]


def flight_setups(a0_payload: bytes, max_len: int = 9) -> dict:
    if len(a0_payload) != 8 or a0_payload[0] not in (0xA0, 0xA1):
        raise ValueError("expected an 8-byte A0/A1 bind payload")
    addr, hops = flight_from_identity(*a0_payload[5:8])
    return {"identity": a0_payload[5:8].hex(), "address": addr.hex(), "hops": hops,
            "setups": {ch: [XN_SETUP, "xaddr " + addr.hex(), "ch %d" % ch, "rx %d" % max_len] for ch in hops},
            "limitation": "one mpm-v2 bench hears one hop channel: 2 of every 8 flight packets per instrument"}


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "bind":
        print("\n".join(bind_setup()))
    elif len(sys.argv) >= 3 and sys.argv[1] == "flight":
        import json
        print(json.dumps(flight_setups(bytes.fromhex(sys.argv[2])), indent=1))
    else:
        print(__doc__)
