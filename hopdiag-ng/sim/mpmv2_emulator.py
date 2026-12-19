"""MPM-v2 bench EMULATOR (SIMULATION ONLY): a pseudo-terminal that speaks the bench's line protocol, with the air
supplied by a simulated transmitter through the Python model of the receive path (host/irx4/pysim.py).

Purpose: exercise the real adapter (host/instruments/mpmv2_bench_adapter.py, over mpm-v2's own unmodified
tools/bench/mpm_bench.py) and the engine's LiveInstrument end to end without hardware. It is NOT a model of the
CC2652P: the receive behaviour is the CC2500 model of pysim, and the `info` reply is the bench's documented format
with `emulator=hdrx-pysim` added so a session made with it can never be mistaken for the bench. Time runs at wall
speed (the adapter waits in wall time). Receive commands only: a transmit command is answered with @err, which the
adapter's guard should make impossible anyway."""
from __future__ import annotations

import os
import pty
import select
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "host", "irx4"))
import pysim  # noqa: E402

TRANSMIT = ("tx", "txp", "txraw", "txrxraw", "timing", "fasst", "fasstest", "sfhss", "tfhss", "fhtx", "ack", "pwr", "seq")


class BenchEmulator:
    def __init__(self, world, seed=3):
        self.sim = pysim.PySim(world, seed=seed)
        self.sim.write(b"chip cc2500\n")
        self.sim.out.clear()
        self.master, self.slave = pty.openpty()
        self.port = os.ttyname(self.slave)
        self.received = []
        self.state = {}
        self.transmit_seen = []
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _send(self, line):
        try:
            os.write(self.master, (line + "\r\n").encode())
        except OSError:
            pass

    def _command(self, l):
        self.received.append(l)
        w = l.split()
        if not w:
            return
        if w[0] in TRANSMIT:
            self.transmit_seen.append(l)
            self._send("@err refused by emulator: transmit command")
            return
        if w[0] == "info":
            self._send("@ok bench=1 sniffer=13 dev=cc2652p emulator=hdrx-pysim simulated=1")
            return
        if w[0] in ("preset", "phy", "ch", "sync", "chplan"):
            self.state[w[0] if w[0] != "phy" else "preset"] = l
            self._send("@ok " + l)             # the bench accepts settings; they are applied to the model at capture time
            return
        if w[0] in ("rxraw", "rssiscan", "rssitrace"):
            # the CC2652P covers every rate on one radio; the model has one chip per rate range: route like the IRX4 does
            rate = self._rate()
            if w[0] == "rxraw" and rate > 500_000:
                seq = ["chip nrf24", self.state.get("preset", "")]
            else:
                seq = ["chip cc2500", self.state.get("preset", "") if w[0] == "rxraw" else "phy 500000 250000 812000"]
            seq += [self.state.get(k, "") for k in ("chplan", "ch", "sync")]
            for x in seq:
                if x:
                    self.sim.write((x + "\n").encode())
            self.sim.out.clear()
        self.sim.write((l + "\n").encode())
        while self.sim.out:
            r = self.sim.out.popleft()
            if r.startswith("@"):
                self._send(r)
        if w[0] in ("rxraw", "rssiscan", "rssitrace"):
            self._dev0, self._wall0 = self.sim.now, time.monotonic()

    def _rate(self):
        p = self.state.get("preset", "preset nrf1m").split()
        if p[0] == "phy":
            return int(p[1])
        return {"nrf250k": 250_000, "nrf1m": 1_000_000, "nrf2m": 2_000_000}.get(p[1] if len(p) > 1 else "nrf1m", 1_000_000)

    def _run(self):
        buf = b""
        while not self._stop.is_set():
            if select.select([self.master], [], [], 0.01)[0]:
                try:
                    buf += os.read(self.master, 512)
                except OSError:
                    return
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    self._command(line.decode("ascii", "replace").strip())
            if self.sim.mode:                      # stream the capture at wall speed
                due = self._dev0 + (time.monotonic() - self._wall0) * 1e6
                while self.sim.mode and self.sim.now < due:
                    r = self.sim.readline(0)
                    if r and r.startswith("@"):
                        self._send(r)

    @property
    def phase(self):
        return self.sim.phase

    @phase.setter
    def phase(self, p):
        self.sim.phase = p

    def close(self):
        self._stop.set()
        self._t.join(1)
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass
