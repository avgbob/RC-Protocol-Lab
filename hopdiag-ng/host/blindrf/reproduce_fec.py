#!/usr/bin/env python3
"""Independent reproduction of the TI-style FEC framing decode (Grok, RC-Protocol-Lab 7523828) on raw captures.

Grok's decoder (vendored, unmodified) produces plaintexts. They are then checked by code written here without
reference to Grok's implementation:
  * an independent CRC-16 implementation (bitwise, MSB-first and reflected) for the outer and inner checks
    reported by Grok;
  * an independent ENCODER (convolutional K=3 (7,5), 4x4 block interleaver, PN9 sequence generated here, bit
    reversal) that must reproduce the received coded air bits; the number of differing bits is counted.
A frame counts as reproduced only if both independent checks pass. Captures are located by the configured sync
word and the 32-bit repeated pattern that follows it, found in the data (no frequency or channel is assumed).

  python reproduce_fec.py <transcript or bench log> [...]"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "third_party")]
import analysis as an  # noqa: E402
from hopdiag_fingerprints.decoders.cc2500_fec import decode_cc2500_fec_interleaved  # noqa: E402  (Grok, reused)


# ---------------------------------------------------------------- independent implementations (not Grok's)
def my_pn9(nbytes):
    st, out = 0x1FF, []
    for _ in range(nbytes):
        out.append(st & 0xFF)
        for _ in range(8):
            st = (st >> 1) | ((((st >> 5) ^ st) & 1) << 8)
    return out


def my_rev(b):
    return int("{:08b}".format(b)[::-1], 2)


def my_crc(data, poly, init, reflected=False):
    if reflected:
        crc = init
        for b in data:
            crc ^= b
            for _ in range(8):
                crc = (crc >> 1) ^ poly if crc & 1 else crc >> 1
        return crc & 0xFFFF
    crc = init
    for b in data:
        for i in range(8):
            bit = (b >> (7 - i)) & 1
            top = (crc >> 15) & 1
            crc = ((crc << 1) & 0xFFFF) ^ (poly if top ^ bit else 0)
    return crc


def my_encode(pt):
    """K=3 rate-1/2 conv (g0=111, g1=101), 4x4 interleave per 16 coded bits, XOR bit-reversed PN9"""
    bits = [(b >> (7 - i)) & 1 for b in pt for i in range(8)]
    s1 = s2 = 0
    coded = []
    for u in bits:
        coded += [u ^ s1 ^ s2, u ^ s2]
        s1, s2 = u, s1
    inter = []
    for k in range(0, len(coded), 16):
        blk = coded[k:k + 16]
        inter += [blk[r * 4 + c] for c in range(4) for r in range(4)]
    by = [int("".join(map(str, inter[i:i + 8])), 2) for i in range(0, len(inter), 8)]
    pn = [my_rev(x) for x in my_pn9(len(by))]
    return bytes(a ^ b for a, b in zip(by, pn))


# ---------------------------------------------------------------- capture handling
def bench_lines(path):
    """bench '@raw' lines from a capture transcript ('<ts> <ns> < @raw ...'), a HOPDIAG transcript or a plain list,
    with the sync word configured at the time"""
    sync = None
    out = []
    for l in open(path, encoding="utf-8", errors="replace"):
        l = l.rstrip("\n")
        p = l.split(" ", 3)
        body = p[3] if len(p) == 4 and p[2] in ("<", ">") else l
        d = p[2] if len(p) == 4 and p[2] in ("<", ">") else ("<" if l.startswith("@") else ">")
        if d == ">" and body.startswith("sync "):
            sync = body.split()[1]
        elif body.startswith("@raw") and sync:
            out.append((sync, body))
    return out


def coded_after_address(sync_hex, raw_hex, pattern_bits, nbytes=30):
    """on-air bits = configured sync + captured bits; the coded block starts right after the repeated pattern"""
    sb = an.to_bits(bytes.fromhex(sync_hex))
    bits = sb + an.to_bits(bytes.fromhex(raw_hex))
    pat = [int(x) for x in pattern_bits[-24:]]        # the last 24 address bits: a sync word may have consumed
    hits = [i for i in range(0, min(80, len(bits) - len(pat)) + 1) if bits[i:i + len(pat)] == pat]
    if not hits:                                     # part of a repeated address (e.g. a 1-bit-shifted sync)
        return None
    run_ = [hits[0]]
    for i in hits[1:]:                               # the repeated run: positions 8 bits apart
        if i - run_[-1] == 8:
            run_.append(i)
        else:
            break
    j = run_[-1] + len(pat)
    if len(bits) - j >= 8 * nbytes:
        return bytes(int("".join(map(str, bits[j + 8 * k:j + 8 * k + 8])), 2) for k in range(nbytes))
    return None


def run(paths, rssi_min=-70, address_hex="e6e7e7e7e7"):
    addr = bytes.fromhex(address_hex)
    pattern = "".join("{:08b}".format(b) for b in addr[-4:])        # the repeated 32 address bits
    stats = defaultdict(Counter)
    plains = defaultdict(set)
    for path in paths:
        for sync, l in bench_lines(path):
            p = l.split()
            kv = dict(x.split("=", 1) for x in p[4:] if "=" in x)
            if int(kv.get("rssi", -127)) <= rssi_min:
                stats[path]["below_rssi"] += 1
                continue
            stats[path]["signal"] += 1
            coded = coded_after_address(sync, p[3], pattern)
            if coded is None:
                stats[path]["no_full_block"] += 1
                continue
            stats[path]["full_block"] += 1
            fr = decode_cc2500_fec_interleaved(coded, sync_prefix=addr)          # Grok's decoder
            if fr is None:
                continue
            pt = bytes(fr.plaintext)
            outer = my_crc(addr + pt[:13], 0x1021, 0xFFFF) == (pt[13] << 8 | pt[14])
            inner = my_crc(pt[5:12], 0xA001, 0xFFFF, reflected=True) == (pt[1] << 8 | pt[12])
            re = my_encode(pt)
            diff = sum(bin(a ^ b).count("1") for a, b in zip(re, coded))
            stats[path]["outer_ok_independent"] += outer
            stats[path]["dual_ok_independent"] += outer and inner
            stats[path]["reencode_exact"] += (diff == 0)
            stats[path]["grok_crc_ok"] += bool(fr.crc_ok)
            stats[path]["agree_grok_vs_independent_outer"] += (bool(fr.crc_ok) == outer)
            if outer and inner and diff <= fr.viterbi_errors:
                plains[path].add(pt.hex())
    return {os.path.basename(k): dict(v, distinct_valid_plaintexts=len(plains[k])) for k, v in stats.items()}


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1:]), indent=1))
