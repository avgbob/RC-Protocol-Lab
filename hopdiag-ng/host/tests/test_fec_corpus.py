#!/usr/bin/env python3
"""Regression corpus for the blind FEC framing search (fec_search.py): fast pass with exhaustive fallback vs a pure
exhaustive search on every case.

Accuracy preservation: for every positive case, the best configuration from search_with_fallback() must equal the
best configuration of a pure exhaustive search; every negative control must give no accepted decode in either mode.

Cases (synthetic frames are encoded with Grok's validated encoder, vendored unmodified):
  baseline, long preamble (24 bytes), long constant header (forces the exhaustive fallback), arbitrary per-frame bit
  alignment, coded block starting INSIDE the configured sync word, non-reversed PN9, reflected little-endian CRC,
  short and long blocks, channel bit errors, identical frames only (must be 'clean but unvalidated').
Negative controls: random bits; non-FEC CRC+PN9 frames; ESB frames; real historical XN297Dump captures re-encoded on
air (four stock transmitters); the frozen hardware run's 12-byte captures.
Real hardware windows: the manual series (ch52 after two different sync words; startup beacons with and without an
init established by another window)."""
import os
import random
import sys
import time

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, "..", "blindrf"), os.path.join(H, "..", "third_party"), os.path.join(H, "..", "..", "sim")]
import analysis as an  # noqa: E402
import fec_search as fs  # noqa: E402
from hopdiag_fingerprints.decoders.cc2500_fec import encode_cc2500_fec_interleaved  # noqa: E402
from hopdiag_fingerprints.decoders.checksums import crc16  # noqa: E402
from hopdiag_fingerprints.decoders.xn297 import encode_xn297_normal  # noqa: E402

FIX = os.path.join(H, "..", "..", "tests", "fixtures")
fails = 0
rows = []


def check(ok, what):
    global fails
    print("ok  " if ok else "FAIL", what, flush=True)
    fails += not ok


def bits(b):
    return an.to_bits(b)


def as_caps(onair_frames, rnd, start_jitter=(0, 7), cap_bits=None):
    """bench-like raw captures: each starts a few bits into the preamble (arbitrary alignment), fixed length"""
    caps = []
    for k, fb in enumerate(onair_frames):
        s = rnd.randint(*start_jitter)
        b = fb[s:]
        n = cap_bits or len(b)
        b = (b + [rnd.getrandbits(1) for _ in range(max(0, n - len(b)))])[:n]
        b += [0] * (-len(b) % 8)
        caps.append({"line": k, "t": k * 5000, "ch": 1, "rssi": -40,
                     "data": bytes(int("".join(map(str, b[i:i + 8])), 2) for i in range(0, len(b), 8))})
    return caps


def fec_frame(rnd, addr, payload, preamble=2, header=b"", rev=True, poly=0x1021, init=0xFFFF, refl=False,
              endian="big", flips=0):
    cov = addr + header + payload
    c = crc16(cov, poly=poly, init=init, refin=refl, refout=refl)
    crcb = bytes([c >> 8, c & 0xFF]) if endian == "big" else bytes([c & 0xFF, c >> 8])
    coded = bytearray(encode_cc2500_fec_interleaved(payload + crcb, pn9_bit_reversed=rev, append_crc=False))
    for _ in range(flips):
        i = rnd.randrange(8 * len(coded))
        coded[i // 8] ^= 0x80 >> (i % 8)
    tail = [rnd.getrandbits(1) for _ in range(40)]
    return bits(b"\xaa" * preamble) + bits(addr) + bits(header) + bits(bytes(coded)) + tail


def payloads(rnd, n, length, const_lead=1):
    out = []
    for k in range(n):
        p = bytes([0x20] * const_lead) + bytes([k & 0xFF, rnd.getrandbits(8), 0x80, 0x80, rnd.getrandbits(8)])
        out.append((p + bytes(length))[:length])
    return out


def best(res):
    a = res["accepted"]
    if not a:
        return None
    a = a[0]
    return (a["offset_bits"], a["coded_bytes"], a["pn9_bit_reversed"], a["crc"], a["crc_field"], a["effective_init"])


def run_case(name, vecs, const, expect, sync_note="", known=None, expect_fallback=None):
    t0 = time.monotonic()
    fb = fs.search_with_fallback(vecs, const, known_inits=known)
    t_fb = time.monotonic() - t0
    t0 = time.monotonic()
    ex = fs.search(vecs, const, "exhaustive", known_inits=known)
    t_ex = time.monotonic() - t0
    b_fb, b_ex = best(fb["result"]), best(ex)
    used = fb["result"].get("fallback_used")
    rows.append((name, b_fb, b_ex, used, round(t_fb, 1), round(t_ex, 1)))
    if expect is None:
        check(b_fb is None and b_ex is None, "%-34s no decode in fast+fallback or exhaustive (%.1fs / %.1fs)" % (name, t_fb, t_ex))
        return fb, ex
    check(b_fb == b_ex, "%-34s fast+fallback == exhaustive: %s (fallback %s, %.1fs vs %.1fs)" % (name, b_fb, used, t_fb, t_ex))
    exp_ok = b_fb is not None and all(e is None or b_fb[i] == e for i, e in enumerate(expect))
    check(exp_ok, "%-34s expected %s" % (name, expect))
    if expect_fallback is not None:
        check(used == expect_fallback, "%-34s exhaustive fallback %s" % (name, "needed" if expect_fallback else "not needed"))
    return fb, ex


def struct_vecs(caps, anchored_sync=None):
    st = an.structure(caps, anchored=bool(anchored_sync))
    vecs = fs.on_air_vectors(st["members"], bits(bytes.fromhex(anchored_sync)) if anchored_sync else None)
    const = st.get("constant_prefix_bits", 0) + (32 if anchored_sync else 0)
    return vecs, const


rnd = random.Random(11)
ADDR = bytes.fromhex("5a3c9e17b2")

# ---------------------------------------------------------------- positive synthetic cases
frames = [fec_frame(rnd, ADDR, p) for p in payloads(rnd, 80, 13)]
v, c = struct_vecs(as_caps(frames, rnd))
run_case("baseline 30B block", v, c, (None, 30, True, "crc16_0x1021", "big", None), expect_fallback=False)

frames = [fec_frame(rnd, ADDR, p, preamble=24) for p in payloads(rnd, 80, 13)]
v, c = struct_vecs(as_caps(frames, rnd, start_jitter=(0, 150)))
run_case("long preamble (24 B)", v, c, (None, 30, True, "crc16_0x1021", "big", None))

hdr = bytes.fromhex("0102030405060708")
frames = [fec_frame(rnd, ADDR, p, header=hdr) for p in payloads(rnd, 80, 13, const_lead=6)]
v, c = struct_vecs(as_caps(frames, rnd))
run_case("long constant header (8 B + 6 B)", v, c, (None, 30, True, "crc16_0x1021", "big", None), expect_fallback=True)

frames = [fec_frame(rnd, ADDR, p, preamble=6) for p in payloads(rnd, 80, 13)]
v, c = struct_vecs(as_caps(frames, rnd, start_jitter=(0, 40)))
run_case("arbitrary per-frame alignment", v, c, (None, 30, True, "crc16_0x1021", "big", None))

# block starting inside a configured 32-bit sync: sync = last 31 address bits + first block bit
frames = [fec_frame(rnd, ADDR, p) for p in payloads(rnd, 80, 13)]
sync_bits = None
caps = []
for k, fb in enumerate(frames):
    a0 = 16 + 40                                     # preamble (2 B) + address (5 B): block start
    sb = fb[a0 - 31:a0 + 1]
    sync_bits = sb
    rest = fb[a0 + 1:a0 + 1 + 260]
    rest += [0] * (-len(rest) % 8)
    caps.append({"line": k, "t": k * 5000, "ch": 1, "rssi": -40,
                 "data": bytes(int("".join(map(str, rest[i:i + 8])), 2) for i in range(0, len(rest), 8))})
sync_hex = "%08x" % int("".join(map(str, sync_bits)), 2)
v, c = struct_vecs(caps, sync_hex)
run_case("block starts inside the sync", v, c, (31, 30, True, "crc16_0x1021", "big", None))

frames = [fec_frame(rnd, ADDR, p, rev=False) for p in payloads(rnd, 80, 13)]
v, c = struct_vecs(as_caps(frames, rnd))
run_case("PN9 not bit-reversed", v, c, (None, 30, False, "crc16_0x1021", "big", None))

frames = [fec_frame(rnd, ADDR, p, poly=0x8005, refl=True, endian="little") for p in payloads(rnd, 80, 13)]
v, c = struct_vecs(as_caps(frames, rnd))
run_case("reflected 0x8005, little-endian", v, c, (None, 30, True, "crc16_0x8005_reflected", "little", None))

frames = [fec_frame(rnd, ADDR, p) for p in payloads(rnd, 80, 6)]
v, c = struct_vecs(as_caps(frames, rnd))
run_case("short block (16 B coded)", v, c, (None, 16, True, "crc16_0x1021", "big", None))

frames = [fec_frame(rnd, ADDR, p) for p in payloads(rnd, 80, 30)]
v, c = struct_vecs(as_caps(frames, rnd))
run_case("long block (64 B coded)", v, c, (None, 64, True, "crc16_0x1021", "big", None))

frames = [fec_frame(rnd, ADDR, p, flips=1 if rnd.random() < 0.3 else 0) for p in payloads(rnd, 80, 13)]
v, c = struct_vecs(as_caps(frames, rnd))
run_case("channel bit errors (30 % of blocks)", v, c, (None, 30, True, "crc16_0x1021", "big", None))

one = payloads(rnd, 1, 13)[0]
frames = [fec_frame(rnd, ADDR, one) for _ in range(60)]
v, c = struct_vecs(as_caps(frames, rnd))
fb, ex = run_case("identical frames only", v, c, None)
check(bool(fb["result"].get("clean_but_unvalidated") or ex.get("clean_but_unvalidated")),
      "identical frames reported as 'clean but unvalidated', not as a decoding failure")

# ---------------------------------------------------------------- negative controls
v = [[rnd.getrandbits(1) for _ in range(400)] for _ in range(80)]
run_case("NEG random bits", v, 0, None)

import synthetic_tx as stx  # noqa: E402
w = stx.gfsk250k()
v, c = struct_vecs(as_caps([bits(w.air[f[3]]) + [rnd.getrandbits(1) for _ in range(120)] for f in w.frames[:120]], rnd))
run_case("NEG non-FEC CRC+PN9 frames", v, c, None)
w = stx.esb2m()
v, c = struct_vecs(as_caps([bits(w.air[f[3]]) + [rnd.getrandbits(1) for _ in range(120)] for f in w.frames[:120]], rnd))
run_case("NEG ESB frames", v, c, None)

import re  # noqa: E402
pkt = re.compile(r"A=\s*([0-9A-Fa-f ]+?)\s+P\(\d+\)=\s*([0-9A-Fa-f ]+)|P:\s*([0-9A-Fa-f ]+)")
for fn in sorted(os.listdir(os.path.join(FIX, "historical_xn297dump"))):
    if fn.endswith(".md"):
        continue
    addr, pls = None, []
    for m in pkt.finditer(open(os.path.join(FIX, "historical_xn297dump", fn), errors="replace").read()):
        if m.group(1):
            addr = bytes.fromhex(m.group(1).replace(" ", ""))
            pls.append(bytes.fromhex(m.group(2).replace(" ", "")))
        elif m.group(3):
            pls.append(bytes.fromhex(m.group(3).replace(" ", "")))
    onair = [bits(b"\xaa\xaa" + encode_xn297_normal(addr, p)) + [rnd.getrandbits(1) for _ in range(160)] for p in pls[:150]]
    v, c = struct_vecs(as_caps(onair, rnd))
    run_case("NEG real XN297 %s" % fn[:22], v, c, None)

fz = os.path.join(FIX, "hw_blind_20261218_120011", "acquisitions", "A036.txt")
v, c = struct_vecs(an.parse_raw(open(fz).read().splitlines()))
run_case("NEG frozen run 12-byte captures", v, c, None)

# ---------------------------------------------------------------- real hardware windows (manual series)
def manual(name, rmin=-70):
    sync, L = None, []
    for l in open(os.path.join(FIX, "manual_auto_scan_01_subset", name + ".log")):
        p = l.rstrip().split(" ", 3)
        if len(p) != 4:
            continue
        if p[2] == ">" and p[3].startswith("sync "):
            sync = p[3].split()[1]
        if p[2] == "<" and p[3].startswith("@raw"):
            kv = dict(x.split("=", 1) for x in p[3].split()[4:] if "=" in x)
            if int(kv.get("rssi", -127)) > rmin:
                L.append(p[3])
    return an.parse_raw(L), sync


cps, sy = manual("ch52_sync_cfcfcfcf")
v, c = struct_vecs(cps, sy)
fb, _ = run_case("REAL ch52 after sync cfcfcfcf", v, c, (31, 30, True, "crc16_0x1021", "big", "0x130F"))
known = fs.known_init_table(fb["result"]["accepted"][:1])
cps, sy = manual("ch52_sync_e7e7e7e7")
v, c = struct_vecs(cps, sy)
run_case("REAL ch52 after sync e7e7e7e7", v, c, (32, 30, True, "crc16_0x1021", "big", "0x130F"))
check(crc16(bytes.fromhex("e6e7e7e7e7"), poly=0x1021, init=0xFFFF) == 0x130F,
      "solved init 0x130F = CRC-16/CCITT(0xFFFF) over the 5 leading frame bytes (matches the independent analysis)")
cps, sy = manual("startup_ch50_sync_aa55")
v, c = struct_vecs(cps)
run_case("REAL startup beacons, no prior", v, c, (39, 30, True, "crc16_0x1021", "big", "0x130F"))
run_case("REAL startup, init from ch52 window", v, c, (None, 30, True, "crc16_0x1021", "big", "0x130F"), known=known)

print("\n%-36s %-52s %-9s %7s %7s" % ("case", "best (fast+fallback)", "fallback", "fast+fb", "exhaust"))
for r in rows:
    print("%-36s %-52s %-9s %6.1fs %6.1fs" % (r[0][:36], str(r[1])[:52], r[3], r[4], r[5]))
print("FAILURES:", fails)
sys.exit(1 if fails else 0)
