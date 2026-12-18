#!/usr/bin/env python3
"""SIMULATED unfamiliar transmitters for the blind-discovery tests (not hardware, not any real product).

Each world is built from explicit on-air bits, so the emulated bench (`bench_emulator.Emulator`) syncs, captures and
measures them physically. Ground truth is returned separately and is never given to the discovery engine.

  gfsk250k : 250 kbit/s, 4-byte 0xAA preamble, 32-bit sync, length byte, PN9 whitening, CRC-16 (0x8005, 0xFFFF)
             over length+payload, 12 hop channels, one packet per 9 ms hop          (a CC2500-style link)
  esb2m    : 2 Mbit/s, 1-byte preamble, 5-byte address, 9-bit packet control field, CRC-16 CCITT (0xFFFF) over
             address+PCF+payload, 4 channels, 2 packets per 5 ms hop                  (an nRF24 ESB-style link)
  dsss1m   : 1 Mchip/s, no preamble, each data bit spread by a 64-chip code (inverted for 0), 23 ms frame
             period on 8 channels                                                     (outside the decoders)
"""
from __future__ import annotations

import random



def _bits_to_bytes(bits):
    bits = list(bits) + [0] * (-len(bits) % 8)
    return bytes(int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))


def _bytes_to_bits(b):
    return [(x >> (7 - i)) & 1 for x in b for i in range(8)]


def crc_bits(bits, w, poly, init):
    reg, top, mask = init, 1 << (w - 1), (1 << w) - 1
    for b in bits:
        fb = ((reg & top) != 0) ^ b
        reg = ((reg << 1) & mask) ^ (poly if fb else 0)
    return [(reg >> (w - 1 - i)) & 1 for i in range(w)]


def pn9(n):
    st, out = 0x1FF, []
    for _ in range(n):
        out.append(st & 0xFF)
        for _ in range(8):
            fb = ((st >> 5) ^ st) & 1
            st = (st >> 1) | (fb << 8)
    return bytes(out)


class SynthWorld:
    """Same interface as bench_emulator.World: frames (t, ch, None, key, None, dbm, kind), air_bits, rate_of,
    level, airtime_us, frames_between; a looping schedule."""

    def __init__(self, name, frames, air, rate, period, truth, wifi=(1, 22), seed=1):
        self.name, self.frames, self.air, self.rate, self.period, self.truth = name, frames, air, rate, period, truth
        self.wifi, self.tx_on, self.rnd = wifi, True, random.Random(seed)

    def air_bits(self, f):
        return self.air[f[3]]

    def rate_of(self, f):
        return self.rate

    def level(self, f, mhz_off):
        """received level at a receiver tuned mhz_off above 2400: flat over about 1.5 x the bit rate, then 30 dB/MHz"""
        d = abs(f[1] - mhz_off) - 0.75 * self.rate / 1e6
        lv = f[5] - 30 * max(0.0, d)
        return int(round(lv)) if lv > -120 else -127

    def airtime_us(self, f):
        return int(8 * len(self.air[f[3]]) * 1e6 / self.rate)

    def frames_between(self, t0, t1):
        if not self.tx_on:
            return []
        out, base = [], (t0 // self.period) * self.period
        while base < t1:
            for f in self.frames:
                if t0 <= base + f[0] < t1:
                    out.append((base + f[0],) + f[1:])
            base += self.period
        return out


def gfsk250k(seed=1):
    rnd = random.Random(seed)
    hops = [6, 31, 44, 15, 70, 52, 25, 61, 38, 9, 77, 48]
    sync = bytes.fromhex("9b3c5e21")
    ident = bytes.fromhex("7d41a6")
    frames, air, slot = [], {}, 9000
    sticks = [0x80, 0x80, 0x20, 0x80]
    n = len(hops) * 30
    for k in range(n):
        sticks[0] = (0x80 + int(100 * (((k * 7) % 61) / 30.0 - 1))) & 0xFF
        payload = bytes([k & 0xFF]) + ident + bytes(sticks) + bytes([0x00, 0x05])
        body = bytes([len(payload)]) + payload
        crc = _bits_to_bytes(crc_bits(_bytes_to_bits(body), 16, 0x8005, 0xFFFF))
        wh = bytes(a ^ b for a, b in zip(body + crc, pn9(len(body) + 2)))
        bits = b"\xaa" * 4 + sync + wh
        key = ("g", k)
        air[key] = bits
        frames.append((k * slot + rnd.randint(-3, 3), hops[k % len(hops)], None, key, None, -40, "tx"))
    truth = {"rate": 250000, "channels": sorted(hops), "hop_order": hops, "slot_us": slot,
             "tour_us": slot * len(hops), "sync": sync.hex(), "crc": "crc16 poly 0x8005 init 0xFFFF over length+payload",
             "whitening": "PN9", "payload_len": 10, "identity_bytes": ident.hex()}
    return SynthWorld("gfsk250k", frames, air, 250000, n * slot, truth)


def esb2m(seed=2):
    rnd = random.Random(seed)
    hops = [17, 42, 29, 66]
    addr = bytes.fromhex("e7b2c41f03")
    frames, air, hop_us = [], {}, 5000
    n = 400
    for k in range(n):
        pay = bytes([k & 0xFF, (k >> 8) & 0xFF, 0x80, 0x7F, 0x80, (0x30 + k) & 0xFF, 0x00, 0x11, 0x22, 0x33])
        pcf = [(len(pay) >> (5 - i)) & 1 for i in range(6)] + [(k >> 1) & 1, k & 1, 0]
        bits = _bytes_to_bits(addr) + pcf + _bytes_to_bits(pay)
        bits = bits + crc_bits(bits, 16, 0x1021, 0xFFFF)
        pre = [1, 0, 1, 0, 1, 0, 1, 0] if bits[0] == 1 else [0, 1, 0, 1, 0, 1, 0, 1]
        key = ("e", k)
        air[key] = _bits_to_bytes(pre + bits)
        hop = (k // 2) % len(hops)
        frames.append(((k // 2) * hop_us + (k % 2) * 1200 + rnd.randint(-2, 2), hops[hop], None, key, None, -45, "tx"))
    truth = {"rate": 2000000, "channels": sorted(hops), "hop_order": hops, "slot_us": hop_us, "tour_us": hop_us * 4,
             "address": addr.hex(), "crc": "crc16 ccitt init 0xFFFF over address+PCF+payload (ESB, 9-bit PCF)",
             "payload_len": 10}
    return SynthWorld("esb2m", frames, air, 2000000, (n // 2) * hop_us, truth)


def dsss1m(seed=3):
    rnd = random.Random(seed)
    code = [rnd.getrandbits(1) for _ in range(64)]
    code[20:28] = [1, 0, 1, 0, 1, 0, 1, 0]          # a 1-byte sync candidate occurs in the code
    hops = [5, 19, 33, 47, 61, 75, 12, 54]
    frames, air, per = [], {}, 23000
    for k in range(len(hops) * 20):
        data = [rnd.getrandbits(1) for _ in range(36)]
        chips = []
        for b in data:
            chips += code if b else [1 - c for c in code]
        key = ("d", k)
        air[key] = _bits_to_bytes(chips)
        frames.append((k * per, hops[k % len(hops)], None, key, None, -42, "tx"))
    truth = {"rate": 1000000, "channels": sorted(hops), "hop_order": hops, "slot_us": per, "tour_us": per * len(hops),
             "modulation": "DSSS 64 chips per bit, no preamble"}
    return SynthWorld("dsss1m", frames, air, 1000000, len(hops) * 20 * per, truth)


WORLDS = {"gfsk250k": gfsk250k, "esb2m": esb2m, "dsss1m": dsss1m}


class StagedWorld(SynthWorld):
    """A transmitter with power states, generated on the fly (SIMULATED):
      transmitter only  : bind beacons on one channel (own sync word), 250 kbit/s, CC2500-style framing
      receiver powered  : for bind_s, beacons + weaker receiver replies 600 us after each beacon
      linked            : 12-channel hopping with another sync word, controls in the payload
    The operator-side test code sets tx_on, rx_on_us (emulator time of the receiver power-on) and controls."""

    HOPS = [6, 31, 44, 15, 70, 52, 25, 61, 38, 9, 77, 48]
    BIND_CH, BIND_SYNC, LINK_SYNC = 50, bytes.fromhex("c3a5964b"), bytes.fromhex("9b3c5e21")
    IDENT = bytes.fromhex("7d41a6")

    def __init__(self, bind_s=1.5, check="crc", startup_s=None):
        super().__init__("staged250k", [], {}, 250000, 1, {}, wifi=(1, 22))
        self.rx_on_us = None
        self.tx_on_us = None              # emulator time of the last transmitter power-on (startup burst)
        self.startup_us = int(startup_s * 1e6) if startup_s else None
        self.check = check
        self.bind_us = int(bind_s * 1e6)
        self.controls = {"ail": 0x80, "ele": 0x80, "thr": 0x00, "rud": 0x80, "sw": 0x00, "trim": 0x40}
        self.truth = {"rate": 250000, "bind_channel": self.BIND_CH, "link_channels": sorted(self.HOPS),
                      "hop_order": self.HOPS, "tour_us": 9000 * 12, "link_sync": self.LINK_SYNC.hex(),
                      "bind_sync": self.BIND_SYNC.hex(), "crc": "crc16 0x8005 init 0xFFFF, PN9",
                      "payload": "counter, id[3], ail, ele, thr, rud, sw, trim"}

    def _frame(self, sync, payload):
        body = bytes([len(payload)]) + payload
        if self.check == "sum8":                 # an 8-bit additive checksum, no whitening: not a CRC
            return b"\xaa" * 4 + sync + body + bytes([sum(body) & 0xFF])
        crc = _bits_to_bytes(crc_bits(_bytes_to_bits(body), 16, 0x8005, 0xFFFF))
        return b"\xaa" * 4 + sync + bytes(a ^ b for a, b in zip(body + crc, pn9(len(body) + 2)))

    def mode_at(self, t):
        if self.rx_on_us is None or t < self.rx_on_us:
            return "beacon"
        return "bind" if t < self.rx_on_us + self.bind_us else "link"

    def frames_between(self, t0, t1):
        if not self.tx_on:
            return []
        out = []
        # beacons every 5 ms while not linked; with a startup phase: fast 'B0' beacons for startup_us after power-on,
        # then 'B1' beacons every 20 ms
        for k in range(t0 // 5000, t1 // 5000 + 1):
            t = k * 5000
            if not (t0 <= t < t1) or self.mode_at(t) == "link":
                continue
            startup = self.startup_us is not None and self.tx_on_us is not None and t < self.tx_on_us + self.startup_us
            if self.startup_us is not None and not startup and k % 4:
                continue
            pay = bytes([0xB0 if startup else 0xB1]) + self.IDENT + bytes([0x00, 0x05])
            key = ("b", pay)
            self.air.setdefault(key, self._frame(self.BIND_SYNC, pay))
            out.append((t, self.BIND_CH, None, key, None, -40, "tx"))
            if self.mode_at(t) == "bind" and not startup:
                rp = bytes([0xB2]) + bytes.fromhex("5ae0") + self.IDENT[:1]
                rk = ("r", rp)
                self.air.setdefault(rk, self._frame(self.BIND_SYNC, rp))
                out.append((t + 600, self.BIND_CH, None, rk, None, -60, "reply"))
        for k in range(t0 // 9000, t1 // 9000 + 1):
            t = k * 9000
            if not (t0 <= t < t1) or self.mode_at(t) != "link":
                continue
            c = self.controls
            pay = bytes([k & 0xFF]) + self.IDENT + bytes([c["ail"], c["ele"], c["thr"], c["rud"], c["sw"], c["trim"]])
            key = ("l", pay)
            self.air.setdefault(key, self._frame(self.LINK_SYNC, pay))
            out.append((t, self.HOPS[k % 12], None, key, None, -40, "tx"))
        return out


WORLDS["staged250k"] = StagedWorld
