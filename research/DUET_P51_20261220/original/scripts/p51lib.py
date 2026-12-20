"""Shared helpers for the P-51 bind forensics (offline, analysis only).

Decoding reuses the repository's pinned XN297 frame recovery (hopdiag-ng/host/xn297probe/xn297_py.py): the constants
and CRC helpers are imported from it; only the search space is restricted to the framing that every SGF22/F35/P-51
frame uses (5-byte address, enhanced, scrambled), which makes a full-corpus pass practical. validate_against_probe()
checks the restricted decoder against the repository's full probe() on real lines.
"""
import hashlib
import importlib.util
import json
import os

BIND_ADDR = "c7953cbba5"
BIND_PERIOD_V13 = 15910
DATA_PERIOD_V13 = 3970
WRAP = 1 << 32

_X = None


def load_xn297(repo_hopdiag_ng):
    global _X
    p = os.path.join(repo_hopdiag_ng, "host", "xn297probe", "xn297_py.py")
    spec = importlib.util.spec_from_file_location("xn297_py_pinned", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    _X = m
    return m, hashlib.sha256(open(p, "rb").read()).hexdigest()


def decode_enh5(air):
    """Enhanced, scrambled, 5-byte address XN297 frame. Returns (addr_hex, payload_bytes, pid) or None."""
    X = _X
    L = 5
    s = lambda i: X._s(True, i)
    if len(air) < L + 3:
        return None
    addr = bytes(air[L - 1 - i] ^ s(L - 1 - i) for i in range(L))
    b = air[L:]
    size = (b[0] ^ s(L)) >> 1
    if size > 32 or L + size + 2 > len(X.SCR) or len(b) < size + 4:
        return None
    pay = bytes(X._br(((b[i + 1] << 2) | (b[i + 2] >> 6)) & 0xFF) ^
                X._br(((s(L + i + 1) << 2) | (s(L + i + 2) >> 6)) & 0xFF) for i in range(size))
    crc = X._crc_buf(X.CRC_INIT, air[:L + size + 1])
    crc = X._crc16(crc, b[size + 1] & 0xC0, 2)
    crc ^= X._xorout(True, 8 * (L + size) + 10)
    rx = ((b[size + 1] << 10) | (b[size + 2] << 2) | (b[size + 3] >> 6)) & 0xFFFF
    if crc != rx:
        return None
    pid = (((b[0] ^ s(L)) & 1) << 1) | (((b[1] ^ s(L + 1)) >> 7) & 1)
    return addr.hex(), pay, pid


def classify(addr, pay, flight_addr):
    n = len(pay)
    if addr == BIND_ADDR:
        if n == 8 and pay[0] == 0xA0:
            return "A0"
        if n == 8 and pay[0] == 0xA1:
            return "A1"
        if n == 0:
            return "BIND_EMPTY"
        if n == 6 and pay[0] in (0x50, 0x51):
            return "CONFIRM_5X"
        return "BIND_OTHER_%d" % n
    if flight_addr and addr == flight_addr:
        if n == 9:
            return "CTRL"
        if n == 1:
            return "STATUS1"
        if n == 0:
            return "FLIGHT_EMPTY"
        return "FLIGHT_OTHER_%d" % n
    return "OTHER_ADDR"


def crc8_07(bs):
    c = 0
    for x in bs:
        c ^= x
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def v13_identity(id1, id3):
    """Source-derived (SGF22_nrf24l01.ino @0030585a, F35_initialize_identity): address 55 id1 00 id3 crc8."""
    a = [0x55, id1, 0x00, id3]
    return bytes(a + [crc8_07(a)]).hex()


def v13_hops(id1, id2, id3):
    """Source-derived F35_set_hops: row = sum % 5 (SGF22_set_hops), order = sum & 3."""
    table = None  # filled by caller from the source table when needed
    s = (id1 + id2 + id3) & 0xFF
    return s, s % 5, s & 3


def unwrap(ts):
    out, off, prev = [], 0, None
    for t in ts:
        if prev is not None and t < prev and prev - t > WRAP // 2:
            off += WRAP
        out.append(t + off)
        prev = t
    return out


def load_session(sd):
    idx = [json.loads(l) for l in open(os.path.join(sd, "captures", "index.jsonl"))]
    caps = []
    for r in idx:
        cid = r["id"]
        raw = open(os.path.join(sd, "captures", cid + ".lines"), "rb").read()
        meta = json.load(open(os.path.join(sd, "captures", cid + ".json")))
        caps.append({"id": cid, "index": r, "meta": meta, "raw": raw,
                     "sha_ok": hashlib.sha256(raw).hexdigest() == r["lines_sha256"]})
    return caps


def raw_lines(raw):
    for l in raw.decode(errors="replace").splitlines():
        w = l.split()
        if len(w) >= 4 and w[0] == "@raw":
            try:
                yield int(w[1]), int(w[2]), bytes.fromhex(w[3]), l
            except ValueError:
                continue
