#!/usr/bin/env python3
"""ctypes wrapper of xn297_probe.c + mpm-v2 frame.c (built on first use from the pinned checkout $MPMV2_DIR)."""
import ctypes, os, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))


class Match(ctypes.Structure):
    _fields_ = [("addr_len", ctypes.c_uint8), ("enhanced", ctypes.c_uint8), ("scramble", ctypes.c_uint8),
                ("len", ctypes.c_uint8), ("pid", ctypes.c_uint8), ("addr", ctypes.c_uint8 * 5), ("payload", ctypes.c_uint8 * 32)]


def _lib():
    d = os.environ.get("MPMV2_DIR")
    if not d:
        raise SystemExit("set MPMV2_DIR to the pinned mpm-v2 checkout")
    so = os.path.join(os.environ.get("HDNG_BUILD", "/tmp"), "libxn297probe.so")
    src = [os.path.join(HERE, "xn297_probe.c"), os.path.join(d, "src", "core", "frame.c")]
    if not os.path.exists(so) or any(os.path.getmtime(s) > os.path.getmtime(so) for s in src):
        subprocess.run(["cc", "-O2", "-shared", "-fPIC", "-w", "-I", os.path.join(d, "src", "core"), "-I", os.path.join(d, "tests"),
                        "-o", so] + src, check=True)
    L = ctypes.CDLL(so)
    L.xp_probe.restype = ctypes.c_int
    L.xp_encode.restype = ctypes.c_int
    return L


_L = None


def probe(air: bytes, max_out=8):
    """-> list of dicts (address as given to XN297_SetTXAddr, mode, payload); only CRC-valid hypotheses"""
    global _L
    _L = _L or _lib()
    out = (Match * max_out)()
    n = _L.xp_probe(bytes(air), len(air), out, max_out)
    return [{"addr": bytes(m.addr[:m.addr_len]).hex(), "addr_len": m.addr_len, "enhanced": bool(m.enhanced),
             "scramble": bool(m.scramble), "payload": bytes(m.payload[:m.len]).hex(), "pid": m.pid if m.enhanced else None}
            for m in out[:max(n, 0)]]


def encode(addr: bytes, enhanced: bool, scramble: bool, payload: bytes, pid=0) -> bytes:
    global _L
    _L = _L or _lib()
    buf = (ctypes.c_uint8 * 1400)()
    n = _L.xp_encode(addr, len(addr), int(enhanced), int(scramble), payload, len(payload), pid, buf)
    return bytes(buf[:n])
