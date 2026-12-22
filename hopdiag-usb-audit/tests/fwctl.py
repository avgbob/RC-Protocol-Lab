"""ctypes wrapper of harness/p51ctl_harness.cpp (the firmware's control core compiled for the PC)."""
import ctypes, os, subprocess, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
_lib = None
ST = dict(armed=0, requested=1, pending=2, override=3, active=4, restart_req=5, session=6, lines=7, rejects=8, revokes=9,
          polls=10, bytes_in=11, max_bytes_poll=12, effective=13, note=14, out_len=15,
          staged=16, releases=17, formatted=18, out_full=19)


# FWCTL_VARIANT=c3x runs the same tests against the experimental c3x control core (fw/control3x-src);
# FWCTL_VARIANT=c4r3: the c4 r3 corrective core (fw/control4r3-src) with the c4 harness glue.
# FWCTL_VARIANT=c4 against the USBCTL3 candidate core (fw/control4-src), whose harness glue sends one chunk of at most
# min(64, rate) bytes per service call like the firmware (G3: the host read rate is settable with FW.rate()).
VARIANT = os.environ.get("FWCTL_VARIANT", "c2")


def lib():
    global _lib
    if _lib is None:
        c3x = VARIANT in ("c3x", "c4", "c4r3")
        out = Path(tempfile.gettempdir()) / f"libp51ctl_{VARIANT}_{os.getpid()}.so"
        src = {"c3x": "fw/control3x-src/Multiprotocol", "c4": "fw/control4-src/Multiprotocol",
               "c4r3": "fw/control4r3-src/Multiprotocol"}.get(VARIANT, "fw/control-src/Multiprotocol")
        flag = {"c3x": ["-DP51CTL_C3X"], "c4": ["-DP51CTL_C4"], "c4r3": ["-DP51CTL_C4", "-DP51CTL_C4R3"]}.get(VARIANT, [])
        subprocess.run(["g++", "-O1", "-shared", "-fPIC", "-o", str(out), str(ROOT / "harness/p51ctl_harness.cpp"),
                        "-I", str(ROOT / src)] + flag, check=True)
        L = ctypes.CDLL(str(out))
        L.h_feed.argtypes = [ctypes.c_char_p, ctypes.c_int]; L.h_time.argtypes = [ctypes.c_uint32]
        L.h_service.argtypes = [ctypes.c_char_p, ctypes.c_int]; L.h_stat.restype = ctypes.c_long; L.h_cfg_hash.restype = ctypes.c_ulong
        if c3x:
            L.h_stale_left.restype = ctypes.c_uint32; L.h_counters.argtypes = [ctypes.c_uint32]
        _lib = L
    return _lib


def frame(body):
    x = 0
    for c in body.encode():
        x ^= c
    return f"{body}*{x:02X}"


class FW:
    def __init__(self):
        self.L = lib(); self.L.h_reset(); self.t = 1000; self.buf = ctypes.create_string_buffer(4096)

    def set(self, option=2, tx=0, bind=0, host=1, scope=1):
        self.L.h_set(option, tx, bind, host); self.L.h_scope(scope)

    def rate(self, r):
        self.L.h_rate(r)

    def at(self, t):
        self.t = t; self.L.h_time(t)

    def service(self):
        self.L.h_service(self.buf, 4096)
        return self.buf.value.decode()

    def raw(self, data, t=None, calls=4):
        if t is not None: self.at(t)
        self.L.h_feed(data.encode("latin-1"), len(data))
        return "".join(self.service() for _ in range(calls))

    def cmd(self, body, t=None):
        return self.raw(frame(body) + "\n", t).strip()

    def st(self, k):
        return self.L.h_stat(ST[k])

    def init(self):
        return self.L.h_protocol_init()

    def hash(self, i):
        return f"{self.L.h_cfg_hash(i):08x}"


def fields(line):
    line = line.strip()
    body, _, ck = line.rpartition("*")
    x = 0
    for c in body.encode():
        x ^= c
    assert ck == f"{x:02X}", line
    f = body.split(",")
    return {"seq": int(f[1]), "ok": f[2] == "OK", "code": f[3], **dict(kv.split("=", 1) for kv in f[4:])}
