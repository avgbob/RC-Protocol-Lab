"""Simulated transmitter/receiver pairs with operator-driven states, for the hardware-free workflow and for the
held-out planner evaluation (SIMULATION ONLY; no real product is modelled).

A world answers frames_between(t0, t1) for the state the simulated operator put it in (attribute `phase`, set by the
simulated instrument when the application's operator prompt is answered):

  tx_off                 nothing on air
  tx_on                  transmitter alone: bind beacons on one channel
  startup                receiver powered: beacons plus weaker receiver replies, then the link starts
  link_rest, link_<control>_<position>, link_<control>_sweep
                         the bound link (single channel or round-robin hopping); control bytes follow the phase
  rx_only                receiver alone: its own beacon on another channel

Interface: sim/synthetic_tx.SynthWorld (frames are (t_us, MHz above 2400, None, key, None, dBm, kind))."""
from __future__ import annotations

import random

import synthetic_tx as stx

POS = {"rest": None, "half": 0x80, "full": 0xFF, "left": 0x12, "right": 0xEE, "quarter": 0x40, "half_left": 0x49,
       "half_right": 0xB7, "p1": 0x10, "p2": 0x80, "p3": 0xF0, "press": 0x01, "hold": 0x02, "away": 0x48, "back": 0x40,
       "any": 0x04}
NORM = {"rest": 0.0, "quarter": 0.25, "half": 0.5, "full": 1.0, "left": -1.0, "half_left": -0.5, "half_right": 0.5, "right": 1.0}


class DemoWorld:
    def __init__(self, name="demo250k", rate=250_000, seed=11, hop=6, whiten=True, crc_poly=0x8005, crc_init=0xFFFF,
                 period_us=8000, controls=(("throttle", "oneway"), ("steering", "centred")), wifi=(1, 13), rx_beacon=True,
                 same_sync=True, encoding=None):
        r = random.Random(seed)
        self.encoding, self._rj = encoding, random.Random(seed + 1)
        self.name, self.rate, self.wifi = name, rate, wifi
        self.sync = bytes(r.randrange(256) for _ in range(4))
        self.bind_sync = bytes(r.randrange(256) for _ in range(4))
        if same_sync:                    # one address for binding and for the link
            self.bind_sync = self.sync
        self.ident = bytes(r.randrange(256) for _ in range(3))
        self.rx_ident = bytes(r.randrange(256) for _ in range(3))
        pool = [c for c in range(24, 80)]
        r.shuffle(pool)
        self.bind_ch, self.rx_ch = pool[0], pool[1]
        self.hops = sorted(pool[2:2 + hop])
        r.shuffle(self.hops)
        self.period, self.whiten, self.poly, self.init = period_us, whiten, crc_poly, crc_init
        self.controls = [c[0] for c in controls]
        self.kinds = dict(controls)
        self.rx_beacon = rx_beacon
        self.phase, self.phase_t0, self.tx_on, self.air = "tx_off", 0, True, {}
        self.truth = {"rate": rate, "bind_channel": self.bind_ch, "link_channels": sorted(self.hops), "hop_order": self.hops,
                      "link_sync": self.sync.hex(), "bind_sync": self.bind_sync.hex(), "period_us": period_us,
                      "crc": "crc16 poly 0x%04X init 0x%04X over length+payload" % (crc_poly, crc_init),
                      "whitening": "PN9" if whiten else "none", "identity": self.ident.hex(),
                      "receiver_channel": self.rx_ch if rx_beacon else None, "receiver_identity": self.rx_ident.hex(),
                      "control_bytes": {c: 5 + i for i, c in enumerate(self.controls)}}

    # ------------------------------------------------------------------ SynthWorld interface
    def air_bits(self, f):
        return self.air[f[3]]

    def rate_of(self, f):
        return self.rate

    def level(self, f, mhz_off):
        d = abs(f[1] - mhz_off) - 0.75 * self.rate / 1e6
        lv = f[5] - 30 * max(0.0, d)
        return int(round(lv)) if lv > -120 else -127

    def airtime_us(self, f):
        return int(8 * len(self.air[f[3]]) * 1e6 / self.rate)

    def set_phase(self, phase, now_us):
        if phase != self.phase:
            self.phase, self.phase_t0 = phase, now_us

    def _ctl_packed(self, t):
        """sub-byte encodings for the control-attribution tests: throttle 10-bit little-endian across bytes 0-1 with a
        'throttle active' flag in byte 1 bit 7 and constant bits between, steering signed int8 inverted, a mix byte
        (throttle and steering), a sum8 check over these bytes. Jitter of +-2 counts on each held value."""
        p = self.phase or ""
        x = {"throttle": 0.0, "steering": 0.0}
        for c in x:
            if p.startswith("link_%s_" % c):
                x[c] = NORM.get(p.rsplit("_", 1)[1] if not p.endswith(("half_left", "half_right")) else
                                "_".join(p.rsplit("_", 2)[1:]), 0.0)
        j = self._rj.randint
        th = max(0, min(1023, int(x["throttle"] * 1023) + j(-2, 2)))
        st = int(-x["steering"] * 100) + j(-1, 1)
        b0, b1 = th & 0xFF, ((th >> 8) & 3) | 0x50 | (0x80 if x["throttle"] > 0.05 else 0)
        b2, b3 = st & 0xFF, max(0, min(255, 0x80 + int(x["throttle"] * 40) + int(x["steering"] * 30) + j(-1, 1)))
        body = bytes([b0, b1, b2, b3])
        return body + bytes([sum(body) & 0xFF])

    # ------------------------------------------------------------------ frames
    def _frame(self, sync, payload):
        body = bytes([len(payload)]) + payload
        crc = stx._bits_to_bytes(stx.crc_bits(stx._bytes_to_bits(body), 16, self.poly, self.init))
        data = body + crc
        if self.whiten:
            data = bytes(a ^ b for a, b in zip(data, stx.pn9(len(data))))
        return b"\xaa" * 4 + sync + data

    def _ctl(self, t):
        if getattr(self, "encoding", None) == "packed":
            return self._ctl_packed(t)
        out = []
        for c in self.controls:
            rest = 0x00 if self.kinds[c] == "oneway" else 0x80
            v = rest
            p = self.phase or ""
            if p.startswith("link_%s_" % c):
                pos = p.rsplit("_", 1)[1]
                if pos == "sweep":
                    k = ((t - self.phase_t0) // 20000) % 64
                    v = (k * 8 if k < 32 else (63 - k) * 8) & 0xFF
                else:
                    v = POS.get(pos, rest) if POS.get(pos) is not None else rest
            out.append(v)
        return bytes(out)

    def frames_between(self, t0, t1):
        p = self.phase or "tx_off"
        out = []
        if p == "tx_off":
            return out
        if p == "rx_only":
            if self.rx_beacon:
                for k in range(t0 // 40000 + 1, t1 // 40000 + 1):
                    pay = bytes([0xB2]) + self.rx_ident + bytes([k & 0xFF])
                    key = ("r", pay)
                    self.air.setdefault(key, self._frame(self.bind_sync, pay))
                    out.append((k * 40000, self.rx_ch, None, key, None, -52, "rx"))
            return out
        linked = p.startswith("link") or (p == "startup" and t0 > self.phase_t0 + 1_500_000)
        T = self.period
        for k in range(t0 // T + 1, t1 // T + 1):
            t = k * T
            if not linked:
                pay = bytes([0xB1]) + self.ident + bytes([k & 0xFF, (k >> 8) & 0xFF])
                key = ("b", pay)
                self.air.setdefault(key, self._frame(self.bind_sync, pay))
                out.append((t, self.bind_ch, None, key, None, -42, "tx"))
                if p == "startup" and self.rx_beacon:
                    rp = bytes([0xB2]) + self.rx_ident + bytes([k & 0xFF])
                    rk = ("r", rp)
                    self.air.setdefault(rk, self._frame(self.bind_sync, rp))
                    out.append((t + 900, self.bind_ch, None, rk, None, -58, "rx"))
            else:
                pay = bytes([0xD0]) + self.ident + bytes([k & 0xFF]) + self._ctl(t)
                key = ("l", pay)
                self.air.setdefault(key, self._frame(self.sync, pay))
                out.append((t, self.hops[k % len(self.hops)], None, key, None, -42, "tx"))
        return out


class EnergyOnlyWorld(DemoWorld):
    """a transmitter the module cannot demodulate (spread-spectrum style bursts): energy and timing only"""

    def __init__(self, name="spread", seed=5, **kw):
        super().__init__(name=name, seed=seed, **kw)
        self.truth = {"rate": None, "link_channels": sorted(self.hops), "demodulable": False}

    def rate_of(self, f):
        return 1_000_000

    def _frame(self, sync, payload):
        r = random.Random(int.from_bytes(bytes(payload), "big") & 0xFFFF)
        return bytes(r.randrange(256) for _ in range(48))


def fast_world(name="esb1m", seed=7):
    """a 1 Mbit/s link with an 8-bit preamble and a 5-byte address: outside the module's blind envelope"""
    w = DemoWorld(name=name, rate=1_000_000, seed=seed, hop=4, whiten=False, crc_poly=0x1021, period_us=4000)
    w.truth["blind_envelope"] = False
    return w


WORLDS = {
    "demo250k": lambda: DemoWorld(),
    "single125k": lambda: DemoWorld(name="single125k", rate=125_000, seed=23, hop=1, whiten=False, crc_poly=0x1021, period_us=12000),
    "spread": lambda: EnergyOnlyWorld(),
    "esb1m": fast_world,
    # development world for the bind -> link transition (NOT a held-out world: H4 of test_irx4_heldout stays held out)
    "dualsync_dev": lambda: DemoWorld(name="dualsync_dev", seed=5151, hop=4, same_sync=False, period_us=7000),
    # development world for sub-byte control attribution (packed, signed, inverted, mixed, flag, check)
    "packed_dev": lambda: DemoWorld(name="packed_dev", seed=5252, hop=3, period_us=6000, encoding="packed"),
}


# ---------------------------------------------------------------------------------------------------------------
# XN297-family link at 1 Mbit/s (outside the blind envelope; reachable through the chip-family preamble capture)
def xn297_air(addr, payload, scramble=True):
    """on-air bytes after the 71 0F 55 preamble for a plain (not enhanced) XN297 frame: the exact inverse of
    host/xn297probe/xn297_py.probe, which is itself checked against the reference implementation"""
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host", "xn297probe"))
    import xn297_py as x
    L = len(addr)
    air = bytearray(addr[L - 1 - j] ^ x._s(scramble, j) for j in range(L))
    air += bytes(x._br(payload[i]) ^ x._s(scramble, L + i) for i in range(len(payload)))
    crc = x._crc_buf(x.CRC_INIT, bytes(air)) ^ x._xorout(scramble, 8 * len(air))
    return bytes(air) + bytes([crc >> 8, crc & 0xFF])


class Xn297World(DemoWorld):
    def __init__(self, name="xn297_1m", seed=31, hop=4, scramble=True, addr_len=5, payload_len=10, period_us=4000, noise_only=False,
                 rate=1_000_000):
        super().__init__(name=name, rate=rate, seed=seed, hop=hop, period_us=period_us)
        r = random.Random(seed + 1)
        self.addr = bytes(r.randrange(256) for _ in range(addr_len))
        self.scramble, self.plen, self.noise_only = scramble, payload_len, noise_only
        self.truth = {"rate": rate, "family": None if noise_only else "xn297", "address": self.addr.hex(), "scrambled": scramble,
                      "payload_bytes": payload_len, "link_channels": sorted(self.hops), "bind_channel": self.bind_ch,
                      "blind_envelope": False}

    def _frame(self, sync, payload):
        r = random.Random(int.from_bytes(bytes(payload), "big") & 0xFFFFFF)
        if self.noise_only:                 # the preamble followed by bytes that are not an XN297 frame
            return b"\x55\x71\x0f\x55" + bytes(r.randrange(256) for _ in range(34))
        pay = (bytes(payload) + bytes(self.plen))[:self.plen]
        return b"\x55\x71\x0f\x55" + xn297_air(self.addr, pay, self.scramble)


WORLDS["xn297_1m"] = lambda: Xn297World()
# a generic 4-stick XN297 toy aircraft with a switch, buttons and trims (contributor-workflow tests; no real product)
AIRCRAFT_CONTROLS = (("throttle", "oneway"), ("elevator", "centred"), ("rudder", "centred"), ("aileron", "centred"),
                     ("switch3", "switch3"), ("shoulder", "press"), ("shoulderlong", "hold"), ("trimthr", "trim"),
                     ("trimele", "trim"), ("trimrud", "trim"), ("trimail", "trim"), ("other", "free"))


class Xn297Aircraft(Xn297World):
    def __init__(self):
        super().__init__(name="xn297_aircraft", seed=37, payload_len=18)
        DemoWorld.__init__(self, name="xn297_aircraft", rate=1_000_000, seed=37, hop=4, period_us=4000, controls=AIRCRAFT_CONTROLS)
        self.truth = dict(self.truth if isinstance(self.truth, dict) else {}, family="xn297", address=self.addr.hex(),
                          payload_bytes=18, link_channels=sorted(self.hops))


WORLDS["xn297_aircraft"] = lambda: Xn297Aircraft()
