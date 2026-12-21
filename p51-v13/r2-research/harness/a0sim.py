#!/usr/bin/env python3
"""Executable model of the R2 A0 bind workload: REAL firmware callbacks + modelled timer, ISRs and radio.

REAL (compiled from source by a0_harness.cpp): SGF22_nrf24l01.ino (R2 = 897aca5 buildsrc, or V13 0030585a),
XN297_EMU.ino, NRF24l01_SPI.ino, the F35 state machine, every SPI byte, p51_note_callback (lateness hook,
which reads TCNT1 - OCR1A itself), p51_record / p51_service (the USB log, parsed by ../r2_evidence.py).

MODELLED (every number is a named parameter, see Params):
  Timer   TIMER2: 0.5 us ticks, 16-bit, ARR=0xFFFF, CCR1 without preload (verified from the compiled ELF and
          board package, see TIMER_WRAP_CAUSAL_AUDIT.md).  Scheduler = compiled loop() order:
            CCR1 += 2*ret  ->  SR = ~CC1IF  ->  diff = uxth(CCR1 - CNT)  ->  bit15 ? Short-CB : spin on CC1IF
          A compare whose match falls in (end - race_before, end + race_after] of the CCR1 store is LOST:
          diff == 0, the flag is clear, the spin ends at the next match, 65,536 ticks later.
  CPU     time from callback entry to the CCR1 store, per F35 state at entry (FITTED to the hardware
          lateness counters: see A0_ALTERNATION_CAUSAL_AUDIT.md section 6).
  ISRs    MULTI serial frames from the radio: frame period, bytes per frame, 120 us per byte (100 kbaud 8E2),
          per-byte USART2 ISR cost and the end-of-frame TIMER3 ISR cost (ASSUMED costs).
  Radio   nRF24 power-state model in a0_harness.cpp: startup after power-up as a HYPOTHESIS
          (0 none, 1 fixed, 2 long only after a long power-down); launch = TX_DS delay from payload write
          when the chip is already in standby (FITTED to DONE-475).
A passing model is NOT hardware validation.
"""
from __future__ import annotations

import ctypes
import os
import random
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
P51 = HERE.parents[1]
SRC = P51 / "buildsrc" / "Multiprotocol"
HH = P51 / "host-harness"
BUILD = Path(tempfile.gettempdir()) / "p51-a0sim"
sys.path.insert(0, str(HERE.parent))
import r2_evidence  # noqa: E402

WRAP_US = 32768.0
TICK = 0.5


def build(kind):
    BUILD.mkdir(parents=True, exist_ok=True)
    out = BUILD / f"a0{kind}.so"
    srcs = [HERE / "a0_harness.cpp", SRC / "SGF22_nrf24l01.ino", SRC / "XN297_EMU.ino", SRC / "NRF24l01_SPI.ino",
            HH / "v13" / "SGF22_nrf24l01_V13_0030585a.ino"]
    if not out.exists() or out.stat().st_mtime < max(p.stat().st_mtime for p in srcs):
        fw = '"SGF22_nrf24l01.ino"' if kind == "diag" else '"v13/SGF22_nrf24l01_V13_0030585a.ino"'
        subprocess.run(["g++", "-std=gnu++11", "-O1", "-shared", "-fPIC", "-w", "-I", str(SRC), "-I", str(HH),
                        "-DSRC_DIAG" if kind == "diag" else "-DSRC_V13", f"-DFIRMWARE_SGF22={fw}",
                        str(HERE / "a0_harness.cpp"), "-o", str(out)], check=True)
    return out


_N = [0]


def load(kind):
    _N[0] += 1
    path = BUILD / f"i{os.getpid()}-{_N[0]}-{kind}.so"
    shutil.copy(build(kind), path)
    lib = ctypes.CDLL(str(path))
    os.unlink(path)                       # mapping stays valid
    lib.h_take_elapsed.restype = ctypes.c_double
    lib.h_set_costs.argtypes = [ctypes.c_double] * 3
    lib.h_set_radio.argtypes = [ctypes.c_double, ctypes.c_int]
    lib.h_set_startup.argtypes = [ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double]
    lib.h_callback.restype = ctypes.c_uint16
    lib.h_cdc_take.restype = ctypes.c_uint32
    lib.h_state.restype = ctypes.c_uint8
    lib.h_txev_get.argtypes = [ctypes.c_uint32] + [ctypes.POINTER(ctypes.c_double)] * 4 + [ctypes.POINTER(ctypes.c_uint8)]
    return lib


@dataclass
class Params:
    kind: str = "diag"
    rx: int = 0
    bind: bool = True
    # CPU (FITTED, us from callback entry to CCR1 store, per F35 state at entry; diag enum)
    cost_send: float = 164.0          # F35_ACQUIRE_SEND_A0 (payload encode + SPI write + log record)
    cost_poll: float = 11.33          # F35_ACQUIRE_WAIT_TX / F35_FLIGHT_WAIT_TX (one STATUS read)
    cost_other: float = 25.0
    restart_us: float = 0.7           # Short-CB path: CCR1 store -> next callback entry (ASSUMED)
    exit_us: float = 0.3              # spin exit at CC1IF -> callback entry (ASSUMED)
    # race (compiled order; hardware compare semantics unknown -> both bounds are parameters)
    race_before: float = 0.5          # 'edge' semantics: CNT already equal at the store also loses
    race_after: float = 0.1           # store -> SR clear (~7 CPU cycles) (ASSUMED)
    # MULTI serial ISR source (ASSUMED costs; period/size are the hardware-observed 7 ms / ~29 bytes)
    serial: bool = True
    frame_period: float = 6999.5
    frame_bytes: int = 29
    byte_us: float = 120.0
    isr_byte_us: float = 1.0
    isr_end_us: float = 4.0
    frame_offset: float | None = None
    frame_jitter_us: float = 0.0      # uniform +- per frame start (radio-side scheduling, ASSUMED)
    isr_jitter_us: float = 0.0        # uniform +- per ISR cost (ASSUMED)
    # radio hypothesis (a0_harness.cpp h_set_startup) and FITTED launch
    startup_mode: int = 1
    startup_long: float = 1500.0
    startup_short: float = 0.0
    startup_thr: float = 5000.0
    launch: float = 460.0
    seed: int = 1


class Sim:
    def __init__(self, p: Params):
        self.p = p
        self.rng = random.Random(p.seed)
        self.lib = load(p.kind)
        self.lib.h_set_costs(0.0, 0.0, 0.0)
        self.lib.h_set_radio(p.launch, 1)
        self.lib.h_set_startup(p.startup_mode, p.startup_long, p.startup_short, p.startup_thr)
        self.lib.h_set_rx(p.rx)
        self.lib.h_set_option(0)
        self.lib.h_set_serial(1)
        self.lib.h_set_bind(1 if p.bind else 0)
        off = p.frame_offset if p.frame_offset is not None else self.rng.uniform(0, p.frame_period)
        self.frame0 = off
        self.usb = bytearray()
        self.events = []        # (start, state, ret, end, outcome) per callback
        self.lost = []          # (callback index, deadline us)

    # ---- ISR time inside [a, b): returns total ISR cost, extending the interval as ISRs add time
    def _isr_points(self, a, b):
        p = self.p
        if not p.serial:
            return []
        out = []
        k0 = int((a - self.frame0 - p.frame_bytes * p.byte_us - 300) // p.frame_period)
        k = max(k0, 0)
        while True:
            f = self.frame0 + k * p.frame_period + self._fj(k)
            if f > b:
                break
            for i in range(p.frame_bytes):
                t = f + (i + 1) * p.byte_us
                if a <= t < b:
                    out.append((t, p.isr_byte_us + self._ij(k, i)))
            te = f + p.frame_bytes * p.byte_us + 250.0           # TIMER3 CC2: 500 ticks after the last byte
            if a <= te < b:
                out.append((te, p.isr_end_us + self._ij(k, 99)))
            k += 1
        return out

    def _fj(self, k):          # deterministic per-frame jitter (same value every time frame k is queried)
        j = self.p.frame_jitter_us
        return 0.0 if not j else random.Random(self.p.seed * 1000003 + k).uniform(-j, j)

    def _ij(self, k, i):
        j = self.p.isr_jitter_us
        return 0.0 if not j else random.Random((self.p.seed * 1000003 + k) * 131 + i).uniform(-j, j)

    def _run_cpu(self, start, cost):
        end = start + cost
        seen = set()
        while True:
            pts = [x for x in self._isr_points(start, end) if x[0] not in seen]
            if not pts:
                return end
            for t, c in pts:
                seen.add(t)
                end += c

    def _exit(self, m):
        """Callback entry after the compare at m: spin exit, delayed if an ISR is running at m."""
        t = m + self.p.exit_us
        for ti, c in self._isr_points(m - 5.0, m + 0.001):
            if ti <= m < ti + c:
                t = ti + c + self.p.exit_us
        return t

    def run(self, until_us):
        p, lib = self.p, self.lib
        lib.h_set_now(0)
        lib.h_init()
        lib.h_take_elapsed()
        t = 0.0
        deadline = 0.0
        while t < until_us:
            start = t
            lib.h_set_now(int(start))
            lib.h_set_ocr(int(round(deadline / TICK)) & 0xFFFF)
            st = lib.h_state()
            ret = lib.h_callback()
            lib.h_take_elapsed()
            cost = p.cost_send if st in (0, 3, 7) else p.cost_poll if st in (1, 8) else p.cost_other
            end = self._run_cpu(start, cost)
            new_deadline = deadline + ret
            m = new_deadline                              # match instant (deadlines are on the tick grid)
            if end - p.race_before < m <= end + p.race_after:
                outcome = "LOST"
                self.lost.append((len(self.events), new_deadline))
                new_deadline += WRAP_US
                nxt = self._exit(new_deadline)
            elif m <= end - p.race_before:
                outcome = "SHORT"
                nxt = end + p.restart_us
            else:
                outcome = "WAIT"
                nxt = self._exit(m)
                if m - end > 1800:                          # idle: USB service as the firmware does
                    lib.h_set_now(int(end + 50))
                    for _ in range(40):
                        lib.h_service()
                    lib.h_take_elapsed()
                    buf = ctypes.create_string_buffer(4096)
                    n = lib.h_cdc_take(buf, 4096)
                    self.usb += buf.raw[:n]
            self.events.append((start, st, ret, end, outcome))
            deadline = new_deadline
            t = nxt
        return self

    def txev(self):
        out = []
        w, r, d, pd = (ctypes.c_double() for _ in range(4))
        s = ctypes.c_uint8()
        for i in range(self.lib.h_ntxev_get()):
            self.lib.h_txev_get(i, ctypes.byref(w), ctypes.byref(r), ctypes.byref(d), ctypes.byref(pd), ctypes.byref(s))
            out.append({"write": w.value, "ready": r.value, "done": d.value, "pd_len": pd.value, "state": s.value})
        return out

    def capture_analysis(self):
        """Parse the firmware's own USB log with the independent hardware-capture parser."""
        d = tempfile.mkdtemp(prefix="a0sim-cap-")
        Path(d, "usb.raw").write_bytes(bytes(self.usb))
        res = r2_evidence.analyse(d)
        shutil.rmtree(d, ignore_errors=True)
        return res


NRF_REG = {0x00: "CONFIG", 0x01: "EN_AA", 0x02: "EN_RXADDR", 0x03: "SETUP_AW", 0x04: "SETUP_RETR", 0x05: "RF_CH",
           0x06: "RF_SETUP", 0x07: "STATUS", 0x0A: "RX_ADDR_P0", 0x10: "TX_ADDR", 0x11: "RX_PW_P0", 0x17: "FIFO_STATUS",
           0x1C: "DYNPD", 0x1D: "FEATURE"}


def decode_txn(b, n):
    """One SPI transaction (MOSI command + data, MISO recorded in place of data for reads) in words."""
    cmd = b[0]
    status_miso = None
    if cmd < 0x20:
        return f"R {NRF_REG.get(cmd & 0x1F, hex(cmd & 0x1F))} -> {b[1]:02X}" if n > 1 else f"R {cmd:02X}"
    if cmd < 0x40:
        reg = cmd & 0x1F
        val = " ".join(f"{x:02X}" for x in b[1:min(n, 6)])
        return f"W {NRF_REG.get(reg, hex(reg))} = {val}"
    names = {0x61: "R_RX_PAYLOAD", 0xA0: "W_TX_PAYLOAD", 0xB0: "W_TX_PAYLOAD_NOACK", 0xE1: "FLUSH_TX",
             0xE2: "FLUSH_RX", 0x50: "ACTIVATE", 0x60: "R_RX_PL_WID", 0xFF: "NOP"}
    return f"{names.get(cmd, hex(cmd))} ({n - 1} bytes)"


def spi_log(sim):
    lib = sim.lib
    lib.h_log_get.restype = ctypes.c_uint32
    out = []
    buf = ctypes.create_string_buffer(40)
    t = ctypes.c_uint32()
    cfg = ctypes.c_uint8()
    for i in range(lib.h_nlog_get()):
        n = lib.h_log_get(i, buf, ctypes.byref(t), ctypes.byref(cfg))
        b = buf.raw[:min(n, 40)]
        out.append({"t": t.value, "config_before": cfg.value, "text": decode_txn(b, n)})
    return out
