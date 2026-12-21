"""Drive the REAL firmware sources (compiled by harness.cpp) through a port of loop().

What is real: everything in SGF22_nrf24l01.ino, XN297_EMU.ino and NRF24l01_SPI.ino, including
p51_record / p51_service / p51_note_callback, the F35 state machine and every SPI byte.
What is modelled (named, adjustable): CPU time of callbacks, Update_All, snprintf and CDC copy;
the USB host drain rate; aircraft behaviour; radio launch-to-TX_DS (500 us measured, calibration
report 5.3-5.4); reply visibility (932 us after SEND entry, calibration 5.8).

Scheduler: Python port of Multiprotocol.ino loop() lines 749-835 including the outer wait loop
(Update_All whenever > 900 us remain), the two-call service block with a per-call > 1500 us check,
the wrapped-negative guard, the Short-CB path and the lateness hook before each callback.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = ROOT / "buildsrc" / "Multiprotocol"
BUILD = Path(os.environ.get("P51_HARNESS_BUILD", tempfile.gettempdir())) / "p51-harness"
sys.path.insert(0, str(ROOT / "contributor-kit"))
import diagnostic  # noqa: E402

BIND_PERIOD, DATA_PERIOD = 15910, 3970
SEND_STATES_DIAG = {0, 3, 7}       # F35_ACQUIRE_SEND_A0, F35_CONFIRM_A1, F35_FLIGHT_SEND (diag enum)
SEND_STATES_V13 = {0, 3, 4}


def build(kind: str) -> Path:
    BUILD.mkdir(parents=True, exist_ok=True)
    out = BUILD / f"lib{kind}.so"
    sources = [HERE / "harness.cpp", SRC / "SGF22_nrf24l01.ino", SRC / "XN297_EMU.ino", SRC / "NRF24l01_SPI.ino",
               HERE / "v13" / "SGF22_nrf24l01_V13_0030585a.ino"]
    if out.exists() and out.stat().st_mtime > max(p.stat().st_mtime for p in sources):
        return out
    fw = '"SGF22_nrf24l01.ino"' if kind == "diag" else '"v13/SGF22_nrf24l01_V13_0030585a.ino"'
    cmd = ["g++", "-std=gnu++11", "-O1", "-shared", "-fPIC", "-w", "-I", str(SRC), "-I", str(HERE),
           "-DSRC_DIAG" if kind == "diag" else "-DSRC_V13", f"-DFIRMWARE_SGF22={fw}", str(HERE / "harness.cpp"),
           "-o", str(out)]
    subprocess.run(cmd, check=True)
    return out


_COUNTER = 0
_INSTANCES: list = []


@__import__("atexit").register
def _cleanup():
    for p in _INSTANCES:
        try:
            os.unlink(p)
        except OSError:
            pass


def load(kind: str):
    """Fresh library instance (all firmware statics reset)."""
    global _COUNTER
    src = build(kind)
    _COUNTER += 1
    # dlopen() returns an already-loaded handle for a reused path, sharing firmware statics:
    # every instance gets a never-reused file name (removed at interpreter exit).
    path = BUILD / f"inst-{os.getpid()}-{_COUNTER}-{kind}.so"
    shutil.copy(src, path)
    lib = ctypes.CDLL(str(path))
    _INSTANCES.append(path)
    lib.h_take_elapsed.restype = ctypes.c_double
    lib.h_set_costs.argtypes = [ctypes.c_double] * 3
    lib.h_set_radio.argtypes = [ctypes.c_double, ctypes.c_int]
    lib.h_air.argtypes = [ctypes.c_double, ctypes.c_char_p, ctypes.c_uint8]
    lib.h_callback.restype = ctypes.c_uint16
    lib.h_cdc_take.restype = ctypes.c_uint32
    lib.h_log_get.restype = ctypes.c_uint32
    lib.h_encode.restype = ctypes.c_uint32
    for name in ("h_state", "h_config", "h_bind_done"):
        getattr(lib, name).restype = ctypes.c_uint8
    return lib


_ENCODER = None


@__import__("functools").lru_cache(maxsize=None)
def encode(addr: bytes, msg: bytes) -> bytes:
    """Air bytes after the 5-byte address, produced by the firmware's own XN297 encoder."""
    global _ENCODER
    if _ENCODER is None:
        _ENCODER = load("diag")
    buf = ctypes.create_string_buffer(64)
    n = _ENCODER.h_encode(addr, msg, len(msg), buf)
    return buf.raw[5:n]


def crc8(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


BIND_ADDR = bytes.fromhex("C7953CBBA5")
CONFIGS = [(0x08, 0x14, 14, 0, 0, 0, 0), (0x09, 0x13, 14, 0, 0, 0, 0), (0x09, 0x13, 28, 0, 0, 0, 0),
           (0x09, 0x13, 28, 1, 0, 0, 0), (0x09, 0x13, 28, 1, 1, 0, 0), (0x41, 0x0F, 14, 0, 0, 0, 0),
           (0x41, 0x0F, 28, 1, 1, 0, 0), (0x09, 0x13, 0, 0, 0, 1, 0), (0x08, 0x14, 0, 0, 0, 1, 0),
           (0x08, 0x14, 14, 0, 0, 0, 1)]


@dataclass
class Costs:
    """CPU costs in us. ASSUMED unless noted; none is an MCU measurement."""
    send: float = 180.0       # SEND entry -> payload write end: MEASURED 175-189 us (calibration 5.3)
    other_cb: float = 15.0
    update_all: float = 25.0
    update_all_max: float = 0.0
    fmt: float = 120.0        # snprintf
    copy: float = 6.0         # usb_cdcacm_tx incl. direct vcomDataTxCb
    per_byte: float = 0.05
    seed: int = 1


@dataclass
class Aircraft:
    powered_from: float = 0.0
    powered_until: float = float("inf")
    ack_after_a0: int = 3
    reply_status: int = 0xD0
    confirm_from_a1: int = 6
    accepts_identity: tuple | None = None   # None = replies to any identity it is bound to by this sim
    unusual_reply_len: int = 0              # >0: flight replies carry this many bytes (valid but unusual)
    reply_vis: float = 932.0                # SEND entry -> RX_DR visible (calibration 5.8)


@dataclass
class Host:
    rate_Bps: float = 200_000.0                                      # ASSUMED USB drain capability
    connections: list = field(default_factory=lambda: [(0.0, float("inf"))])
    stall: list = field(default_factory=list)


class Sim:
    def __init__(self, kind="diag", rx=0, option=0, bind=True, costs=None, host=None, aircraft=None,
                 launch=500.0, prx_to_ptx_transmits=True, identity=(0x08, 0x14), option_schedule=None,
                 launch_a1=None):
        self.kind = kind
        self.lib = load(kind)
        self.c = costs or Costs()
        self.host = host or Host()
        self.ac = aircraft or Aircraft()
        self.rx = rx
        self.now = 0.0
        self.lib.h_set_costs(self.c.fmt, self.c.copy, self.c.per_byte)
        self.lib.h_set_radio(launch, 1 if prx_to_ptx_transmits else 0)
        self.lib.h_set_launch_a1.argtypes = [ctypes.c_double]
        self.lib.h_set_launch_a1(-1.0 if launch_a1 is None else float(launch_a1))
        self.lib.h_set_rx(rx)
        self.lib.h_set_option(option)
        self.lib.h_set_bind(1 if bind else 0)
        self.option_schedule = sorted(option_schedule or [])
        if kind == "v13":
            self.lib.h_set_identity(identity[0], identity[1])
            self.ident = identity
        else:
            self.ident = (CONFIGS[rx][0], CONFIGS[rx][1]) if rx < len(CONFIGS) else (0x08, 0x14)
        self.captures: dict[int, bytearray] = {}
        self.lateness = []
        self.service_overruns = []
        self.calls_per_gap = []
        self.host_t = 0.0
        self.credit = 0.0
        self.a0_heard = 0
        self.bound = False
        import random
        self.rng = random.Random(self.c.seed)
        self.tx_seen = 0
        self.a1_seen = 0
        # F35_State values: diag enum has CONFIRM_WAIT_TX/LISTEN/COLD_OFF before FLIGHT_SEND
        self.st_a0, self.st_a1 = 0, 3
        self.st_ctrl = 7 if kind == "diag" else 4
        self.listen_state = 9 if kind == "diag" else 6

    # ---------------- host
    def conn(self, t):
        for i, (a, b) in enumerate(self.host.connections):
            if a <= t < b:
                return i
        return None

    def advance_host(self, t):
        if t <= self.host_t:
            return
        dt = t - self.host_t
        self.host_t = t
        i = self.conn(t)
        if i is None or any(a <= t < b for a, b in self.host.stall):
            self.credit = 0.0
            return
        self.credit += dt * self.host.rate_Bps / 1e6
        n = int(self.credit)
        if n:
            buf = ctypes.create_string_buffer(256)
            got = self.lib.h_cdc_take(buf, min(n, 256))
            self.credit -= got
            if got < n:
                self.credit = 0.0            # nothing more queued: no credit banking
            self.captures.setdefault(i, bytearray()).extend(buf.raw[:got])

    # ---------------- aircraft reacts to transmissions recorded by the SPI emulator
    def react(self, entry):
        n = self.lib.h_ntx_get()
        ac = self.ac
        while self.tx_seen < n:
            t, kind, cfg, sent = ctypes.c_uint32(), ctypes.c_uint8(), ctypes.c_uint8(), ctypes.c_uint8()
            self.lib.h_tx_get(self.tx_seen, ctypes.byref(t), ctypes.byref(kind), ctypes.byref(cfg), ctypes.byref(sent))
            self.tx_seen += 1
            if not sent.value or not (ac.powered_from <= entry < ac.powered_until):
                continue
            hi, lo = self.ident
            if kind.value == self.st_a0:
                self.a0_heard += 1
                if self.a0_heard >= ac.ack_after_a0:
                    self.air(entry + ac.reply_vis, encode(BIND_ADDR, b""))
            elif kind.value == self.st_a1:
                self.bound = True
                self.a1_seen += 1
                if self.a1_seen >= ac.confirm_from_a1:
                    # stock-like 51 echo on the bind address; only a listening preset can receive it
                    self.air(entry + ac.reply_vis + 40, encode(BIND_ADDR, bytes([0x51, 0, 0, hi, 0, lo])))
            elif kind.value == self.st_ctrl:
                if self.bound or (ac.accepts_identity == self.ident):
                    addr = bytes([0x55, hi, 0, lo, crc8(bytes([0x55, hi, 0, lo]))])
                    msg = bytes([ac.reply_status] * (ac.unusual_reply_len or 1))
                    self.air(entry + ac.reply_vis, encode(addr, msg))

    def air(self, vis, payload):
        self.lib.h_air(vis, payload, len(payload))

    # ---------------- main loop port (Multiprotocol.ino 749-835)
    def run(self, until_us, rebind_at=None, end_bind_at=None):
        lib = self.lib
        lib.h_set_now(0)
        lib.h_init()
        self.now += lib.h_take_elapsed()
        deadline = self.now
        send_states = SEND_STATES_DIAG if self.kind == "diag" else SEND_STATES_V13
        while self.now < until_us:
            while self.option_schedule and self.option_schedule[0][0] <= self.now:
                lib.h_set_option(self.option_schedule.pop(0)[1])
            if rebind_at is not None and self.now >= rebind_at:
                lib.h_set_bind(1)
                lib.h_set_now(int(self.now)); lib.h_init(); self.now += lib.h_take_elapsed()
                deadline = self.now
                rebind_at = None
            if end_bind_at is not None and self.now >= end_bind_at:
                lib.h_end_bind(); end_bind_at = None
            start = max(self.now, deadline)
            self.now = start
            lib.h_set_serial(1 if self.conn(self.now) is not None else 0)
            self.advance_host(self.now)
            lib.h_set_now(int(self.now))
            lib.h_set_ocr(int(deadline * 2) & 0xFFFF)
            # lateness is measured by the firmware itself (SGF22_callback reads TCNT1 - OCR1A)
            self.lateness.append(start - deadline)
            st = lib.h_state()
            delay = lib.h_callback()
            self.now += self.c.send if st in send_states else self.c.other_cb
            self.now += lib.h_take_elapsed()
            self.react(start)
            deadline += delay
            diff = deadline - self.now
            calls = 0
            if diff < 0:
                continue
            while self.now < deadline:
                if diff > 900:
                    u = self.c.update_all
                    if self.c.update_all_max > u:
                        u = self.rng.uniform(u, self.c.update_all_max)
                    self.now += u
                    for _ in range(2):
                        d = deadline - self.now
                        if d < 0 or d <= 1500:
                            break
                        self.advance_host(self.now)
                        lib.h_set_serial(1 if self.conn(self.now) is not None else 0)
                        lib.h_set_now(int(self.now))
                        lib.h_service()
                        self.now += 1.0 + lib.h_take_elapsed()     # 1 us call overhead (ASSUMED)
                        calls += 1
                        if self.now > deadline:
                            self.service_overruns.append(self.now - deadline)
                    diff = deadline - self.now
                else:
                    self.now = deadline
            if st == self.listen_state:   # gap after FLIGHT_LISTEN (diag enum 9, V13 enum 6)
                self.calls_per_gap.append(calls)
        self.advance_host(self.now + 50_000)
        return self

    # ---------------- outputs
    def capture(self, i=0) -> bytes:
        return bytes(self.captures.get(i, b""))

    def spi_log(self):
        out = []
        buf = ctypes.create_string_buffer(40)
        for i in range(self.lib.h_nlog_get()):
            t, cfg = ctypes.c_uint32(), ctypes.c_uint8()
            n = self.lib.h_log_get(i, buf, ctypes.byref(t), ctypes.byref(cfg))
            out.append((t.value, bytes(buf.raw[:min(n, 40)]), cfg.value))
        return out

    def tx_log(self):
        out = []
        for i in range(self.lib.h_ntx_get()):
            t, kind, cfg, sent = ctypes.c_uint32(), ctypes.c_uint8(), ctypes.c_uint8(), ctypes.c_uint8()
            self.lib.h_tx_get(i, ctypes.byref(t), ctypes.byref(kind), ctypes.byref(cfg), ctypes.byref(sent))
            out.append((t.value, kind.value, cfg.value, sent.value))
        return out


def writes_only(log):
    """SPI transactions that change radio state (MISO data removed); reads are dropped."""
    out = []
    for t, b, cfg in log:
        cmd = b[0]
        if cmd < 0x20 or cmd == 0x61 or cmd == 0xFF:
            continue
        out.append(b)
    return out
